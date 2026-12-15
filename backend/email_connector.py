"""
OmniLocal AI - Connettore Email locale IMAP / SMTP (Fase 3 Personal AI OS).

Legge e invia email direttamente dal PC dell'utente verso il proprio provider
(Gmail con App Password, Aruba, iCloud, Libero, PEC, Custom IMAP/SMTP).
Le credenziali sono cifrate tramite `secrets_vault.py`; l'invio richiede
sempre approvazione umana esplicita in chat (`tool_approval.py`).
"""
from __future__ import annotations

import email
from email.header import decode_header
from email.message import EmailMessage
import html
import imaplib
import re
import smtplib
import ssl
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import database
import secrets_vault

EMAIL_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "gmail",
        "label": "Gmail",
        "imap_host": "imap.gmail.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.gmail.com",
        "smtp_port": 465,
        "smtp_ssl": True,
        "hint": "Attiva 2FA sull'account Google e genera una Password per le app.",
    },
    {
        "id": "icloud",
        "label": "iCloud Mail",
        "imap_host": "imap.mail.me.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.mail.me.com",
        "smtp_port": 587,
        "smtp_ssl": False,
        "hint": "Usa una password specifica per l'app generata su appleid.apple.com.",
    },
    {
        "id": "aruba",
        "label": "Aruba Mail",
        "imap_host": "imaps.aruba.it",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtps.aruba.it",
        "smtp_port": 465,
        "smtp_ssl": True,
        "hint": "Credenziali standard della casella Aruba.",
    },
    {
        "id": "pec_aruba",
        "label": "PEC Aruba",
        "imap_host": "imaps.pec.aruba.it",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtps.pec.aruba.it",
        "smtp_port": 465,
        "smtp_ssl": True,
        "hint": "Casella PEC Aruba: lettura e invio certificato locale.",
    },
    {
        "id": "outlook",
        "label": "Outlook / Hotmail",
        "imap_host": "outlook.office365.com",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.office365.com",
        "smtp_port": 587,
        "smtp_ssl": False,
        "hint": "Se Microsoft blocca l'accesso base IMAP, usa un server MCP OAuth2.",
    },
    {
        "id": "libero",
        "label": "Libero Mail",
        "imap_host": "imapmail.libero.it",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "smtp.libero.it",
        "smtp_port": 465,
        "smtp_ssl": True,
        "hint": "Password casella Libero (verifica IMAP abilitato).",
    },
    {
        "id": "custom",
        "label": "IMAP / SMTP Personalizzato",
        "imap_host": "",
        "imap_port": 993,
        "imap_ssl": True,
        "smtp_host": "",
        "smtp_port": 465,
        "smtp_ssl": True,
        "hint": "Inserisci i parametri IMAP e SMTP del tuo provider.",
    },
]


def sanitize_email_account(acc: Dict[str, Any]) -> Dict[str, Any]:
    pw_enc = str(acc.get("password_enc") or "")
    return {
        "id": acc.get("id", ""),
        "owner_id": acc.get("owner_id", "default"),
        "label": acc.get("label", ""),
        "provider": acc.get("provider", "custom"),
        "email_address": acc.get("email_address", ""),
        "imap_host": acc.get("imap_host", ""),
        "imap_port": int(acc.get("imap_port") or 993),
        "imap_ssl": bool(acc.get("imap_ssl", True)),
        "smtp_host": acc.get("smtp_host", ""),
        "smtp_port": int(acc.get("smtp_port") or 465),
        "smtp_ssl": bool(acc.get("smtp_ssl", True)),
        "username": acc.get("username", ""),
        "has_password": bool(pw_enc),
        "password_masked": secrets_vault.mask_secret(pw_enc) if pw_enc else "",
        "enabled": bool(acc.get("enabled", True)),
        "last_sync_at": acc.get("last_sync_at"),
        "last_error": acc.get("last_error") or "",
        "created_at": acc.get("created_at"),
        "updated_at": acc.get("updated_at"),
    }


def _decode_mime_header(raw: Any) -> str:
    if not raw:
        return ""
    parts: List[str] = []
    try:
        for chunk, enc in decode_header(str(raw)):
            if isinstance(chunk, bytes):
                parts.append(chunk.decode(enc or "utf-8", errors="replace"))
            else:
                parts.append(str(chunk))
    except Exception:
        return str(raw)
    return "".join(parts).strip()


def _strip_html(raw_html: str) -> str:
    txt = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw_html or "")
    txt = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</tr>", "\n", txt)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = html.unescape(txt)
    txt = re.sub(r"[ \t\r\f\v]+", " ", txt)
    txt = re.sub(r"\n{3,}", "\n\n", txt)
    return txt.strip()


def _extract_email_body(msg: email.message.Message) -> Tuple[str, List[str]]:
    plain_parts: List[str] = []
    html_parts: List[str] = []
    attachments: List[str] = []

    if msg.is_multipart():
        for part in msg.walk():
            cdisp = str(part.get("Content-Disposition") or "").lower()
            fname = _decode_mime_header(part.get_filename())
            if fname or "attachment" in cdisp:
                attachments.append(fname or "allegato")
                continue
            ctype = (part.get_content_type() or "").lower()
            payload = part.get_payload(decode=True)
            if payload is None:
                continue
            charset = part.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if ctype == "text/plain":
                plain_parts.append(decoded)
            elif ctype == "text/html":
                html_parts.append(decoded)
    else:
        payload = msg.get_payload(decode=True)
        if payload is not None:
            charset = msg.get_content_charset() or "utf-8"
            decoded = payload.decode(charset, errors="replace")
            if (msg.get_content_type() or "").lower() == "text/html":
                html_parts.append(decoded)
            else:
                plain_parts.append(decoded)

    body = "\n".join(p.strip() for p in plain_parts if p and p.strip()).strip()
    if not body and html_parts:
        body = _strip_html("\n".join(html_parts))
    return body, attachments


def _open_imap(acc: Dict[str, Any], timeout_s: float = 15.0) -> imaplib.IMAP4:
    host = str(acc.get("imap_host") or "").strip()
    port = int(acc.get("imap_port") or 993)
    user = str(acc.get("username") or acc.get("email_address") or "").strip()
    pw = secrets_vault.decrypt_secret(str(acc.get("password_enc") or ""))
    if not host or not user or not pw:
        raise ValueError("Configurazione IMAP incompleta (host, utente o password mancanti).")
    ctx = ssl.create_default_context()
    if acc.get("imap_ssl", True):
        conn: imaplib.IMAP4 = imaplib.IMAP4_SSL(host, port, ssl_context=ctx, timeout=timeout_s)
    else:
        conn = imaplib.IMAP4(host, port, timeout=timeout_s)
        conn.starttls(ssl_context=ctx)
    conn.login(user, pw)
    return conn


def _open_smtp(acc: Dict[str, Any], timeout_s: float = 15.0) -> smtplib.SMTP:
    host = str(acc.get("smtp_host") or "").strip()
    port = int(acc.get("smtp_port") or 465)
    user = str(acc.get("username") or acc.get("email_address") or "").strip()
    pw = secrets_vault.decrypt_secret(str(acc.get("password_enc") or ""))
    if not host or not user or not pw:
        raise ValueError("Configurazione SMTP incompleta.")
    ctx = ssl.create_default_context()
    if acc.get("smtp_ssl", True) or port == 465:
        srv: smtplib.SMTP = smtplib.SMTP_SSL(host, port, timeout=timeout_s, context=ctx)
    else:
        srv = smtplib.SMTP(host, port, timeout=timeout_s)
        srv.ehlo()
        srv.starttls(context=ctx)
        srv.ehlo()
    srv.login(user, pw)
    return srv


def test_email_account(account_id: str) -> Dict[str, Any]:
    acc = database.get_email_account(account_id)
    if not acc:
        raise ValueError(f"Account email '{account_id}' non trovato.")
    imap_ok = False
    smtp_ok = False
    total_inbox = 0
    errors: List[str] = []

    try:
        imap = _open_imap(acc)
        try:
            typ, data = imap.select("INBOX", readonly=True)
            if typ == "OK" and data and data[0]:
                total_inbox = int(data[0].decode(errors="ignore") or 0)
            imap_ok = True
        finally:
            try:
                imap.logout()
            except Exception:
                pass
    except Exception as exc:
        errors.append(f"IMAP: {exc}")

    if acc.get("smtp_host"):
        try:
            smtp = _open_smtp(acc)
            try:
                smtp_ok = True
            finally:
                try:
                    smtp.quit()
                except Exception:
                    pass
        except Exception as exc:
            errors.append(f"SMTP: {exc}")
    else:
        smtp_ok = True

    now = datetime.now(timezone.utc).isoformat()
    err_str = "; ".join(errors)
    database.update_email_account_status(account_id, last_sync_at=now, last_error=err_str)
    return {
        "ok": imap_ok and smtp_ok,
        "imap_ok": imap_ok,
        "smtp_ok": smtp_ok,
        "inbox_count": total_inbox,
        "error": err_str,
    }


def _resolve_target_accounts(account_id: str = "", owner_id: str = "default") -> List[Dict[str, Any]]:
    if account_id:
        acc = database.get_email_account(account_id.strip())
        if acc and acc.get("enabled", True):
            return [acc]
        return []
    return [a for a in database.list_email_accounts(owner_id=owner_id) if a.get("enabled", True)]


def list_email_messages(
    *,
    account_id: str = "",
    owner_id: str = "default",
    folder: str = "INBOX",
    query: str = "",
    unread_only: bool = False,
    limit: int = 15,
) -> Dict[str, Any]:
    import google_connector

    imap_accounts = _resolve_target_accounts(account_id, owner_id)
    google_accounts = [
        a for a in database.list_google_accounts(owner_id=owner_id)
        if a.get("enabled", True) and (not account_id or a["id"] == account_id.strip())
    ]
    if not imap_accounts and not google_accounts:
        return {"ok": False, "error": "Nessun account email o Google collegato in Impostazioni -> Connessioni.", "messages": []}

    limit = max(1, min(int(limit or 15), 40))
    messages: List[Dict[str, Any]] = []
    errors: List[str] = []

    if google_accounts and (not folder or folder.upper() == "INBOX"):
        gres = google_connector.list_gmail_messages(
            account_id=account_id,
            owner_id=owner_id,
            query=query,
            unread_only=unread_only,
            limit=limit,
        )
        messages.extend(gres.get("messages") or [])
        errors.extend(gres.get("errors") or [])

    for acc in imap_accounts:
        try:
            imap = _open_imap(acc)
            try:
                typ, _ = imap.select(folder or "INBOX", readonly=True)
                if typ != "OK":
                    errors.append(f"{acc['email_address']}: cartella '{folder}' non trovata")
                    continue
                criteria: List[str] = []
                if unread_only:
                    criteria.append("UNSEEN")
                q_clean = re.sub(r'["\r\n]+', " ", (query or "").strip())
                if q_clean:
                    criteria.append(f'OR OR SUBJECT "{q_clean}" FROM "{q_clean}" TEXT "{q_clean}"')
                search_expr = " ".join(criteria) if criteria else "ALL"
                typ, data = imap.uid("search", None, search_expr)
                if typ != "OK" or not data or not data[0]:
                    continue
                uids = data[0].split()
                selected_uids = list(reversed(uids[-limit:]))
                for uid_b in selected_uids:
                    uid_s = uid_b.decode("ascii", errors="ignore")
                    ftyp, fdata = imap.uid("fetch", uid_b, "(FLAGS RFC822.HEADER)")
                    if ftyp != "OK" or not fdata:
                        continue
                    raw_hdr = b""
                    flags_line = b""
                    for item in fdata:
                        if isinstance(item, tuple):
                            flags_line = item[0] or b""
                            raw_hdr = item[1] or b""
                    msg = email.message_from_bytes(raw_hdr)
                    is_unread = b"\\Seen" not in flags_line
                    messages.append({
                        "account_id": acc["id"],
                        "account_email": acc["email_address"],
                        "uid": uid_s,
                        "folder": folder or "INBOX",
                        "subject": _decode_mime_header(msg.get("Subject")) or "(senza oggetto)",
                        "from": _decode_mime_header(msg.get("From")),
                        "to": _decode_mime_header(msg.get("To")),
                        "date": _decode_mime_header(msg.get("Date")),
                        "unread": is_unread,
                    })
                database.update_email_account_status(acc["id"], last_sync_at=datetime.now(timezone.utc).isoformat(), last_error="")
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass
        except Exception as exc:
            err = f"{acc.get('email_address')}: {exc}"
            errors.append(err)
            database.update_email_account_status(acc["id"], last_error=str(exc))

    return {"ok": True, "messages": messages[:limit], "errors": errors}


def read_email_message(
    uid: str,
    *,
    account_id: str = "",
    owner_id: str = "default",
    folder: str = "INBOX",
) -> Dict[str, Any]:
    if str(uid or "").strip().startswith("gmail:"):
        import google_connector
        return google_connector.read_gmail_message(uid, account_id=account_id, owner_id=owner_id)
    uid_clean = re.sub(r"[^0-9]", "", str(uid or ""))
    if not uid_clean:
        return {"ok": False, "error": "UID messaggio non valido."}
    accounts = _resolve_target_accounts(account_id, owner_id)
    if not accounts:
        return {"ok": False, "error": "Nessun account email configurato o attivo."}

    last_err = ""
    for acc in accounts:
        try:
            imap = _open_imap(acc)
            try:
                typ, _ = imap.select(folder or "INBOX", readonly=True)
                if typ != "OK":
                    continue
                ftyp, fdata = imap.uid("fetch", uid_clean.encode("ascii"), "(RFC822)")
                if ftyp != "OK" or not fdata:
                    continue
                raw_bytes = b""
                for item in fdata:
                    if isinstance(item, tuple) and len(item) >= 2:
                        raw_bytes = item[1] or b""
                        break
                if not raw_bytes:
                    continue
                msg = email.message_from_bytes(raw_bytes)
                body, attachments = _extract_email_body(msg)
                return {
                    "ok": True,
                    "account_id": acc["id"],
                    "account_email": acc["email_address"],
                    "uid": uid_clean,
                    "subject": _decode_mime_header(msg.get("Subject")) or "(senza oggetto)",
                    "from": _decode_mime_header(msg.get("From")),
                    "to": _decode_mime_header(msg.get("To")),
                    "cc": _decode_mime_header(msg.get("Cc")),
                    "date": _decode_mime_header(msg.get("Date")),
                    "message_id": _decode_mime_header(msg.get("Message-ID")),
                    "attachments": attachments,
                    "body": body[:8000],
                    "truncated": len(body) > 8000,
                }
            finally:
                try:
                    imap.logout()
                except Exception:
                    pass
        except Exception as exc:
            last_err = str(exc)
    return {"ok": False, "error": last_err or f"Messaggio UID {uid_clean} non trovato."}


def send_email_message(
    *,
    to: str,
    subject: str,
    body: str,
    account_id: str = "",
    owner_id: str = "default",
    cc: str = "",
) -> Dict[str, Any]:
    to_clean = (to or "").strip()
    if not to_clean or "@" not in to_clean:
        return {"ok": False, "error": "Indirizzo destinatario 'to' non valido."}
    accounts = _resolve_target_accounts(account_id, owner_id)
    if not accounts:
        import google_connector
        g_accounts = [a for a in database.list_google_accounts(owner_id=owner_id) if a.get("enabled", True)]
        if g_accounts or (account_id and database.get_google_account(account_id)):
            return google_connector.send_gmail_message(
                to=to_clean,
                subject=subject,
                body=body,
                cc=cc,
                account_id=account_id,
                owner_id=owner_id,
            )
        return {"ok": False, "error": "Nessun account email o Google configurato per l'invio."}
    acc = accounts[0]
    msg = EmailMessage()
    msg["From"] = acc["email_address"]
    msg["To"] = to_clean
    if cc and cc.strip():
        msg["Cc"] = cc.strip()
    msg["Subject"] = (subject or "").strip() or "(senza oggetto)"
    msg.set_content(body or "")

    try:
        smtp = _open_smtp(acc)
        try:
            smtp.send_message(msg)
        finally:
            try:
                smtp.quit()
            except Exception:
                pass
        return {"ok": True, "from": acc["email_address"], "to": to_clean, "subject": msg["Subject"]}
    except Exception as exc:
        return {"ok": False, "error": f"Errore invio SMTP ({acc.get('email_address')}): {exc}"}
