"""
OmniLocal AI - Connettore Google OAuth2 nativo (Gmail API + Google Calendar API).

Permette di collegare uno o piu account Google tramite OAuth2 standard
("Collega con Google"), salvando access/refresh token cifrati nel vault locale.
Supporta sia il callback automatico su localhost/HTTPS sia l'incolla manuale
dell'URL/codice quando ci si collega da rete mobile/APK o Tailscale HTTP.
"""
from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
import html
import json
import os
import re
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

import database
import secrets_vault

GOOGLE_AUTH_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_ENDPOINT = "https://www.googleapis.com/oauth2/v2/userinfo"
GMAIL_API_BASE = "https://gmail.googleapis.com/gmail/v1/users/me"
CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"

GOOGLE_SCOPES = [
    "openid",
    "email",
    "profile",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.events",
]

# State monouso in memoria (TTL 15 min) generati da chiamate autenticate.
_PENDING_STATES: Dict[str, Dict[str, Any]] = {}
_STATE_TTL_SEC = 900


def _prune_pending_states() -> None:
    now = time.time()
    expired = [k for k, v in _PENDING_STATES.items() if now - float(v.get("created_at") or 0) > _STATE_TTL_SEC]
    for k in expired:
        _PENDING_STATES.pop(k, None)


def parse_client_secret_json(raw_text: str) -> Dict[str, Any]:
    """Estrae client_id, client_secret e redirect_uris da un client_secret*.json Google."""
    data = json.loads(raw_text)
    if not isinstance(data, dict):
        raise ValueError("JSON credenziali Google non valido.")
    block = data.get("installed") or data.get("web") or data
    if not isinstance(block, dict):
        raise ValueError("Struttura client_secret.json non riconosciuta.")
    cid = str(block.get("client_id") or "").strip()
    csec = str(block.get("client_secret") or "").strip()
    ruris = block.get("redirect_uris") or []
    if not cid or not csec:
        raise ValueError("Mancano client_id o client_secret nel file JSON.")
    return {
        "client_id": cid,
        "client_secret": csec,
        "redirect_uris": [str(u).strip() for u in ruris if str(u).strip()],
        "client_type": "installed" if "installed" in data else "web",
    }


DEFAULT_LOCAL_REDIRECT_URI = "http://127.0.0.1:8000/api/integrations/google/callback"


def resolve_redirect_uri_from_json(parsed: Dict[str, Any], requested_uri: str = "") -> str:
    """Sceglie un redirect_uri valido: per App desktop ('installed') usa sempre loopback :8000."""
    if parsed.get("client_type") == "installed":
        return DEFAULT_LOCAL_REDIRECT_URI
    req = (requested_uri or "").strip()
    ruris = [str(u).strip() for u in (parsed.get("redirect_uris") or []) if str(u).strip()]
    if req and req in ruris:
        return req
    exact_cb = next((u for u in ruris if "/api/integrations/google/callback" in u and "127.0.0.1" in u), "")
    if exact_cb:
        return exact_cb
    any_cb = next((u for u in ruris if "/api/integrations/google/callback" in u), "")
    if any_cb:
        return any_cb
    return DEFAULT_LOCAL_REDIRECT_URI


def get_google_client_config(owner_id: str = "default") -> Dict[str, Any]:
    env_cid = os.environ.get("OMNILOCAL_GOOGLE_CLIENT_ID", "").strip()
    env_csec = os.environ.get("OMNILOCAL_GOOGLE_CLIENT_SECRET", "").strip()
    saved = database.get_google_oauth_client(owner_id=owner_id)
    if saved and saved.get("client_id"):
        csec = secrets_vault.decrypt_secret(str(saved.get("client_secret_enc") or ""))
        return {
            "configured": bool(saved["client_id"] and csec),
            "source": "database",
            "client_id": saved["client_id"],
            "client_secret_masked": secrets_vault.mask_secret(csec) if csec else "",
            "redirect_uri": saved.get("redirect_uri") or "",
        }
    if env_cid and env_csec:
        return {
            "configured": True,
            "source": "env",
            "client_id": env_cid,
            "client_secret_masked": secrets_vault.mask_secret(env_csec),
            "redirect_uri": "",
        }
    return {
        "configured": False,
        "source": "none",
        "client_id": "",
        "client_secret_masked": "",
        "redirect_uri": "",
    }


def sanitize_google_account(acc: Dict[str, Any]) -> Dict[str, Any]:
    scopes = list(acc.get("scopes") or [])
    return {
        "id": acc.get("id", ""),
        "owner_id": acc.get("owner_id", "default"),
        "email": acc.get("email", ""),
        "name": acc.get("name", ""),
        "picture": acc.get("picture", ""),
        "has_gmail": any("gmail" in s for s in scopes) or not scopes,
        "has_calendar": any("calendar" in s for s in scopes) or not scopes,
        "has_refresh_token": bool(acc.get("refresh_token_enc")),
        "enabled": bool(acc.get("enabled", True)),
        "last_sync_at": acc.get("last_sync_at"),
        "last_error": acc.get("last_error") or "",
        "token_expires_at": acc.get("token_expires_at") or "",
        "created_at": acc.get("created_at"),
        "updated_at": acc.get("updated_at"),
    }


def start_oauth_flow(
    *,
    owner_id: str = "default",
    client_id: str = "",
    client_secret: str = "",
    redirect_uri: str = "",
) -> Dict[str, Any]:
    _prune_pending_states()
    cid = (client_id or "").strip()
    csec = (client_secret or "").strip()
    ruri = (redirect_uri or "").strip()

    saved = database.get_google_oauth_client(owner_id=owner_id)
    if not cid and saved:
        cid = str(saved.get("client_id") or "").strip()
    if not csec and saved:
        csec = secrets_vault.decrypt_secret(str(saved.get("client_secret_enc") or ""))
    if not cid:
        cid = os.environ.get("OMNILOCAL_GOOGLE_CLIENT_ID", "").strip()
    if not csec:
        csec = os.environ.get("OMNILOCAL_GOOGLE_CLIENT_SECRET", "").strip()
    if not ruri:
        ruri = (saved.get("redirect_uri") if saved else "") or DEFAULT_LOCAL_REDIRECT_URI

    if not cid or not csec:
        raise ValueError(
            "Inserisci Client ID e Client Secret Google Cloud (oppure carica client_secret.json) prima di collegare."
        )

    database.save_google_oauth_client(
        owner_id=owner_id,
        client_id=cid,
        client_secret_enc=secrets_vault.encrypt_secret(csec),
        redirect_uri=ruri,
    )

    state = secrets.token_urlsafe(24)
    _PENDING_STATES[state] = {
        "owner_id": owner_id or "default",
        "client_id": cid,
        "client_secret": csec,
        "redirect_uri": ruri,
        "created_at": time.time(),
    }

    params = {
        "client_id": cid,
        "redirect_uri": ruri,
        "response_type": "code",
        "scope": " ".join(GOOGLE_SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return {
        "auth_url": f"{GOOGLE_AUTH_ENDPOINT}?{urlencode(params)}",
        "state": state,
        "redirect_uri": ruri,
    }


def _exchange_code_for_tokens_sync(
    *,
    code: str,
    client_id: str,
    client_secret: str,
    redirect_uri: str,
) -> Dict[str, Any]:
    with httpx.Client(timeout=20.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        data = resp.json()
        if resp.status_code != 200 or not data.get("access_token"):
            err = data.get("error_description") or data.get("error") or resp.text
            raise ValueError(f"Errore scambio token Google: {err}")

        u_resp = client.get(
            GOOGLE_USERINFO_ENDPOINT,
            headers={"Authorization": f"Bearer {data['access_token']}"},
        )
        u_data = u_resp.json() if u_resp.status_code == 200 else {}
        return {"token": data, "userinfo": u_data}


def complete_oauth_with_code(
    *,
    code_or_url: str,
    state: str = "",
) -> Dict[str, Any]:
    _prune_pending_states()
    raw = (code_or_url or "").strip()
    extracted_code = raw
    extracted_state = (state or "").strip()

    if raw.startswith("http://") or raw.startswith("https://") or "code=" in raw:
        qs_str = urlparse(raw).query if "://" in raw else raw.lstrip("?")
        qs = parse_qs(qs_str)
        if qs.get("error"):
            raise ValueError(f"Autorizzazione negata da Google: {qs['error'][0]}")
        extracted_code = (qs.get("code") or [""])[0].strip()
        if not extracted_state and qs.get("state"):
            extracted_state = qs["state"][0].strip()

    if not extracted_code:
        raise ValueError("Codice di autorizzazione mancante.")

    pending = _PENDING_STATES.pop(extracted_state, None) if extracted_state else None
    if not pending:
        raise ValueError("Sessione OAuth scaduta o non valida (state mismatch). Riprova cliccando Collega con Google.")

    res = _exchange_code_for_tokens_sync(
        code=extracted_code,
        client_id=pending["client_id"],
        client_secret=pending["client_secret"],
        redirect_uri=pending["redirect_uri"],
    )
    tok = res["token"]
    uinfo = res["userinfo"]
    email_addr = str(uinfo.get("email") or "").strip().lower()
    if not email_addr:
        raise ValueError("Impossibile recuperare l'indirizzo email dell'account Google.")

    expires_in = int(tok.get("expires_in") or 3600)
    expires_at = (datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 60))).isoformat()
    scopes = [s.strip() for s in str(tok.get("scope") or " ".join(GOOGLE_SCOPES)).split() if s.strip()]

    saved = database.upsert_google_account({
        "owner_id": pending["owner_id"],
        "email": email_addr,
        "name": str(uinfo.get("name") or email_addr),
        "picture": str(uinfo.get("picture") or ""),
        "client_id": pending["client_id"],
        "client_secret_enc": secrets_vault.encrypt_secret(pending["client_secret"]),
        "access_token_enc": secrets_vault.encrypt_secret(str(tok["access_token"])),
        "refresh_token_enc": secrets_vault.encrypt_secret(str(tok.get("refresh_token") or "")),
        "token_expires_at": expires_at,
        "scopes": scopes,
        "enabled": True,
        "last_error": "",
    })
    return sanitize_google_account(saved)


def _get_valid_access_token(acc: Dict[str, Any]) -> str:
    access_tok = secrets_vault.decrypt_secret(str(acc.get("access_token_enc") or ""))
    exp_raw = str(acc.get("token_expires_at") or "").strip()
    is_expired = True
    if access_tok and exp_raw:
        try:
            exp_dt = datetime.fromisoformat(exp_raw.replace("Z", "+00:00"))
            if exp_dt.tzinfo is None:
                exp_dt = exp_dt.replace(tzinfo=timezone.utc)
            is_expired = datetime.now(timezone.utc) >= exp_dt
        except ValueError:
            is_expired = True

    if not is_expired and access_tok:
        return access_tok

    refresh_tok = secrets_vault.decrypt_secret(str(acc.get("refresh_token_enc") or ""))
    cid = str(acc.get("client_id") or "").strip() or os.environ.get("OMNILOCAL_GOOGLE_CLIENT_ID", "").strip()
    csec = secrets_vault.decrypt_secret(str(acc.get("client_secret_enc") or "")) or os.environ.get("OMNILOCAL_GOOGLE_CLIENT_SECRET", "").strip()
    if not refresh_tok or not cid or not csec:
        if access_tok:
            return access_tok
        raise ValueError(f"Token Google scaduto per {acc.get('email')}: ricollega l'account in Impostazioni.")

    with httpx.Client(timeout=15.0) as client:
        resp = client.post(
            GOOGLE_TOKEN_ENDPOINT,
            data={
                "client_id": cid,
                "client_secret": csec,
                "refresh_token": refresh_tok,
                "grant_type": "refresh_token",
            },
        )
        data = resp.json()
        if resp.status_code != 200 or not data.get("access_token"):
            err = data.get("error_description") or data.get("error") or resp.text
            database.update_google_account_tokens(acc["id"], last_error=f"Refresh fallito: {err}")
            raise ValueError(f"Refresh token Google fallito ({acc.get('email')}): {err}")

    new_tok = str(data["access_token"])
    expires_in = int(data.get("expires_in") or 3600)
    new_exp = (datetime.now(timezone.utc) + timedelta(seconds=max(60, expires_in - 60))).isoformat()
    database.update_google_account_tokens(
        acc["id"],
        access_token_enc=secrets_vault.encrypt_secret(new_tok),
        token_expires_at=new_exp,
        last_error="",
    )
    return new_tok


def test_google_account(account_id: str) -> Dict[str, Any]:
    acc = database.get_google_account(account_id)
    if not acc:
        raise ValueError(f"Account Google '{account_id}' non trovato.")
    gmail_ok = False
    cal_ok = False
    gmail_total = 0
    errors: List[str] = []

    try:
        tok = _get_valid_access_token(acc)
        hdr = {"Authorization": f"Bearer {tok}"}
        with httpx.Client(timeout=15.0) as client:
            rg = client.get(f"{GMAIL_API_BASE}/profile", headers=hdr)
            if rg.status_code == 200:
                gmail_ok = True
                gmail_total = int(rg.json().get("messagesTotal") or 0)
            else:
                errors.append(f"Gmail API ({rg.status_code}): {rg.text[:160]}")

            rc = client.get(f"{CALENDAR_API_BASE}/calendars/primary", headers=hdr)
            if rc.status_code == 200:
                cal_ok = True
            else:
                errors.append(f"Calendar API ({rc.status_code}): {rc.text[:160]}")
    except Exception as exc:
        errors.append(str(exc))

    now = datetime.now(timezone.utc).isoformat()
    err_str = "; ".join(errors)
    database.update_google_account_tokens(account_id, last_sync_at=now, last_error=err_str)
    return {
        "ok": gmail_ok or cal_ok,
        "gmail_ok": gmail_ok,
        "calendar_ok": cal_ok,
        "gmail_messages_total": gmail_total,
        "error": err_str,
    }


def _resolve_google_accounts(account_id: str = "", owner_id: str = "default") -> List[Dict[str, Any]]:
    if account_id:
        acc = database.get_google_account(account_id.strip())
        return [acc] if (acc and acc.get("enabled", True)) else []
    return [a for a in database.list_google_accounts(owner_id=owner_id) if a.get("enabled", True)]


def list_gmail_messages(
    *,
    account_id: str = "",
    owner_id: str = "default",
    query: str = "",
    unread_only: bool = False,
    limit: int = 15,
) -> Dict[str, Any]:
    accounts = _resolve_google_accounts(account_id, owner_id)
    if not accounts:
        return {"ok": True, "messages": [], "errors": []}

    limit = max(1, min(int(limit or 15), 40))
    messages: List[Dict[str, Any]] = []
    errors: List[str] = []

    for acc in accounts:
        try:
            tok = _get_valid_access_token(acc)
            hdr = {"Authorization": f"Bearer {tok}"}
            q_parts: List[str] = []
            if unread_only:
                q_parts.append("is:unread")
            if query and query.strip():
                q_parts.append(query.strip())
            params: Dict[str, Any] = {"maxResults": limit}
            if q_parts:
                params["q"] = " ".join(q_parts)

            with httpx.Client(timeout=20.0) as client:
                rlist = client.get(f"{GMAIL_API_BASE}/messages", params=params, headers=hdr)
                if rlist.status_code != 200:
                    errors.append(f"Gmail ({acc['email']}): {rlist.text[:160]}")
                    continue
                msg_refs = rlist.json().get("messages") or []
                for ref in msg_refs[:limit]:
                    mid = ref.get("id")
                    if not mid:
                        continue
                    rm = client.get(
                        f"{GMAIL_API_BASE}/messages/{mid}",
                        params={"format": "metadata", "metadataHeaders": ["Subject", "From", "To", "Date"]},
                        headers=hdr,
                    )
                    if rm.status_code != 200:
                        continue
                    md = rm.json()
                    hmap = {
                        str(h.get("name") or "").lower(): str(h.get("value") or "")
                        for h in (md.get("payload", {}).get("headers") or [])
                    }
                    labels = md.get("labelIds") or []
                    messages.append({
                        "account_id": acc["id"],
                        "account_email": acc["email"],
                        "source": "gmail_oauth",
                        "uid": f"gmail:{acc['id']}:{mid}",
                        "folder": "INBOX",
                        "subject": hmap.get("subject") or "(senza oggetto)",
                        "from": hmap.get("from", ""),
                        "to": hmap.get("to", ""),
                        "date": hmap.get("date", ""),
                        "snippet": md.get("snippet", ""),
                        "unread": "UNREAD" in labels,
                    })
            database.update_google_account_tokens(acc["id"], last_sync_at=datetime.now(timezone.utc).isoformat(), last_error="")
        except Exception as exc:
            errors.append(f"{acc.get('email')}: {exc}")
            database.update_google_account_tokens(acc["id"], last_error=str(exc))

    return {"ok": True, "messages": messages[:limit], "errors": errors}


def _b64url_decode_text(raw: str) -> str:
    if not raw:
        return ""
    pad = "=" * (-len(raw) % 4)
    return base64.urlsafe_b64decode(raw + pad).decode("utf-8", errors="replace")


def _strip_html(raw_html: str) -> str:
    txt = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html or "")
    txt = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def _walk_gmail_payload(part: Dict[str, Any], plain_out: List[str], html_out: List[str], attach_out: List[str]) -> None:
    fname = str(part.get("filename") or "").strip()
    if fname:
        attach_out.append(fname)
    mime = str(part.get("mimeType") or "").lower()
    body_data = str((part.get("body") or {}).get("data") or "")
    if body_data:
        decoded = _b64url_decode_text(body_data)
        if mime == "text/plain":
            plain_out.append(decoded)
        elif mime == "text/html":
            html_out.append(decoded)
    for sub in part.get("parts") or []:
        if isinstance(sub, dict):
            _walk_gmail_payload(sub, plain_out, html_out, attach_out)


def read_gmail_message(uid: str, *, account_id: str = "", owner_id: str = "default") -> Dict[str, Any]:
    raw_uid = str(uid or "").strip()
    target_acc_id = account_id
    msg_id = raw_uid
    if raw_uid.startswith("gmail:"):
        parts = raw_uid.split(":", 2)
        if len(parts) == 3:
            target_acc_id = parts[1]
            msg_id = parts[2]
        elif len(parts) == 2:
            msg_id = parts[1]

    accounts = _resolve_google_accounts(target_acc_id, owner_id)
    if not accounts:
        return {"ok": False, "error": "Nessun account Google collegato o attivo."}

    last_err = ""
    for acc in accounts:
        try:
            tok = _get_valid_access_token(acc)
            hdr = {"Authorization": f"Bearer {tok}"}
            with httpx.Client(timeout=20.0) as client:
                r = client.get(f"{GMAIL_API_BASE}/messages/{msg_id}", params={"format": "full"}, headers=hdr)
                if r.status_code != 200:
                    last_err = f"Gmail API ({r.status_code}): {r.text[:160]}"
                    continue
                md = r.json()
                payload = md.get("payload") or {}
                hmap = {
                    str(h.get("name") or "").lower(): str(h.get("value") or "")
                    for h in (payload.get("headers") or [])
                }
                plain_p: List[str] = []
                html_p: List[str] = []
                att_p: List[str] = []
                _walk_gmail_payload(payload, plain_p, html_p, att_p)
                body = "\n".join(x.strip() for x in plain_p if x and x.strip()).strip()
                if not body and html_p:
                    body = _strip_html("\n".join(html_p))
                return {
                    "ok": True,
                    "source": "gmail_oauth",
                    "account_id": acc["id"],
                    "account_email": acc["email"],
                    "uid": f"gmail:{acc['id']}:{msg_id}",
                    "subject": hmap.get("subject") or "(senza oggetto)",
                    "from": hmap.get("from", ""),
                    "to": hmap.get("to", ""),
                    "cc": hmap.get("cc", ""),
                    "date": hmap.get("date", ""),
                    "attachments": att_p,
                    "body": body[:8000],
                    "truncated": len(body) > 8000,
                }
        except Exception as exc:
            last_err = str(exc)
    return {"ok": False, "error": last_err or f"Messaggio Gmail '{msg_id}' non trovato."}


def send_gmail_message(
    *,
    to: str,
    subject: str,
    body: str,
    cc: str = "",
    account_id: str = "",
    owner_id: str = "default",
) -> Dict[str, Any]:
    accounts = _resolve_google_accounts(account_id, owner_id)
    if not accounts:
        return {"ok": False, "error": "Nessun account Google collegato per l'invio."}
    acc = accounts[0]
    msg = EmailMessage()
    msg["From"] = acc["email"]
    msg["To"] = to.strip()
    if cc and cc.strip():
        msg["Cc"] = cc.strip()
    msg["Subject"] = (subject or "").strip() or "(senza oggetto)"
    msg.set_content(body or "")
    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    try:
        tok = _get_valid_access_token(acc)
        with httpx.Client(timeout=20.0) as client:
            r = client.post(
                f"{GMAIL_API_BASE}/messages/send",
                headers={"Authorization": f"Bearer {tok}"},
                json={"raw": raw_b64},
            )
            if r.status_code not in (200, 201):
                return {"ok": False, "error": f"Errore invio Gmail API ({r.status_code}): {r.text[:200]}"}
            data = r.json()
            return {
                "ok": True,
                "source": "gmail_oauth",
                "from": acc["email"],
                "to": to.strip(),
                "subject": msg["Subject"],
                "gmail_id": data.get("id"),
            }
    except Exception as exc:
        return {"ok": False, "error": f"Errore invio Gmail API: {exc}"}


def list_calendar_events(
    *,
    owner_id: str = "default",
    days_ahead: int = 7,
    max_results: int = 20,
    query: str = "",
    account_id: str = "",
) -> Dict[str, Any]:
    accounts = _resolve_google_accounts(account_id, owner_id)
    if not accounts:
        return {
            "ok": False,
            "error": "Nessun account Google collegato. Collegalo in Impostazioni -> Connessioni -> Google Account.",
            "events": [],
        }

    days_ahead = max(1, min(int(days_ahead or 7), 180))
    max_results = max(1, min(int(max_results or 20), 50))
    now_dt = datetime.now(timezone.utc)
    end_dt = now_dt + timedelta(days=days_ahead)
    events: List[Dict[str, Any]] = []
    errors: List[str] = []

    for acc in accounts:
        try:
            tok = _get_valid_access_token(acc)
            params: Dict[str, Any] = {
                "timeMin": now_dt.isoformat(),
                "timeMax": end_dt.isoformat(),
                "singleEvents": "true",
                "orderBy": "startTime",
                "maxResults": max_results,
            }
            if query and query.strip():
                params["q"] = query.strip()

            with httpx.Client(timeout=15.0) as client:
                r = client.get(
                    f"{CALENDAR_API_BASE}/calendars/primary/events",
                    params=params,
                    headers={"Authorization": f"Bearer {tok}"},
                )
                if r.status_code != 200:
                    errors.append(f"Calendar ({acc['email']}): {r.text[:160]}")
                    continue
                for ev in r.json().get("items") or []:
                    st = ev.get("start") or {}
                    en = ev.get("end") or {}
                    events.append({
                        "account_email": acc["email"],
                        "id": ev.get("id", ""),
                        "summary": ev.get("summary") or "(Senza titolo)",
                        "start": st.get("dateTime") or st.get("date") or "",
                        "end": en.get("dateTime") or en.get("date") or "",
                        "location": ev.get("location") or "",
                        "description": (ev.get("description") or "")[:400],
                        "htmlLink": ev.get("htmlLink") or "",
                    })
        except Exception as exc:
            errors.append(f"{acc.get('email')}: {exc}")

    events.sort(key=lambda x: str(x.get("start") or ""))
    return {"ok": True, "events": events[:max_results], "errors": errors}


def create_calendar_event(
    *,
    summary: str,
    start_iso: str,
    end_iso: str = "",
    description: str = "",
    location: str = "",
    owner_id: str = "default",
    account_id: str = "",
) -> Dict[str, Any]:
    accounts = _resolve_google_accounts(account_id, owner_id)
    if not accounts:
        return {"ok": False, "error": "Nessun account Google collegato."}
    acc = accounts[0]
    title = (summary or "").strip()
    start_s = (start_iso or "").strip()
    if not title or not start_s:
        return {"ok": False, "error": "Titolo (summary) e data/ora inizio (start_iso) sono obbligatori."}

    is_date_only = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", start_s))
    if is_date_only:
        end_s = (end_iso or "").strip() or start_s
        start_obj: Dict[str, Any] = {"date": start_s}
        end_obj: Dict[str, Any] = {"date": end_s}
    else:
        if not re.search(r"(Z|[+-]\d{2}:\d{2})$", start_s):
            start_s = f"{start_s}:00" if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", start_s) else start_s
            tz_off = datetime.now().astimezone().strftime("%z")
            if len(tz_off) == 5:
                tz_off = f"{tz_off[:3]}:{tz_off[3:]}"
            start_s = f"{start_s}{tz_off or 'Z'}"
        end_s = (end_iso or "").strip()
        if not end_s:
            dt_s = datetime.fromisoformat(start_s.replace("Z", "+00:00"))
            end_s = (dt_s + timedelta(hours=1)).isoformat()
        elif not re.search(r"(Z|[+-]\d{2}:\d{2})$", end_s):
            end_s = f"{end_s}:00" if re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", end_s) else end_s
            tz_off = datetime.now().astimezone().strftime("%z")
            if len(tz_off) == 5:
                tz_off = f"{tz_off[:3]}:{tz_off[3:]}"
            end_s = f"{end_s}{tz_off or 'Z'}"
        start_obj = {"dateTime": start_s}
        end_obj = {"dateTime": end_s}

    payload: Dict[str, Any] = {
        "summary": title,
        "start": start_obj,
        "end": end_obj,
    }
    if description.strip():
        payload["description"] = description.strip()
    if location.strip():
        payload["location"] = location.strip()

    try:
        tok = _get_valid_access_token(acc)
        with httpx.Client(timeout=15.0) as client:
            r = client.post(
                f"{CALENDAR_API_BASE}/calendars/primary/events",
                headers={"Authorization": f"Bearer {tok}"},
                json=payload,
            )
            if r.status_code not in (200, 201):
                return {"ok": False, "error": f"Errore creazione evento Calendar ({r.status_code}): {r.text[:200]}"}
            ev = r.json()
            return {
                "ok": True,
                "account_email": acc["email"],
                "id": ev.get("id", ""),
                "summary": ev.get("summary", title),
                "htmlLink": ev.get("htmlLink", ""),
            }
    except Exception as exc:
        return {"ok": False, "error": f"Errore Google Calendar: {exc}"}
