/** Utility per ridimensionare le foto lato client prima dell'upload (risparmia banda e RAM su telefono). */

function readFileAsDataUrl(file: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(typeof reader.result === 'string' ? reader.result : '');
    reader.onerror = () => reject(reader.error || new Error('Lettura file fallita'));
    reader.readAsDataURL(file);
  });
}

function loadImage(src: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = () => reject(new Error('Immagine non decodificabile'));
    img.src = src;
  });
}

export interface ResizedImage {
  dataUrl: string;
  mime: string;
  size: number;
  width: number;
  height: number;
}

function base64Bytes(dataUrl: string): number {
  const idx = dataUrl.indexOf(',');
  if (idx < 0) return 0;
  return Math.floor(((dataUrl.length - idx - 1) * 3) / 4);
}

/**
 * Converte un file immagine in data URL ridimensionato lato client.
 * - Le foto (es. 4000x3000 da telefono) vengono scalate a max `maxDim` px e compresse JPEG.
 * - PNG piccoli e SVG restano invariati.
 * - In caso di errore restituisce l'originale (nessun blocco dell'upload).
 */
export async function imageFileToResizedDataUrl(
  file: File,
  maxDim = 1600,
  quality = 0.85,
): Promise<ResizedImage> {
  const original = await readFileAsDataUrl(file);
  const origMime = file.type || 'image/png';
  const fallback: ResizedImage = {
    dataUrl: original,
    mime: origMime,
    size: base64Bytes(original) || file.size,
    width: 0,
    height: 0,
  };
  if (!original || origMime === 'image/svg+xml' || origMime === 'image/gif') {
    return fallback;
  }
  try {
    const img = await loadImage(original);
    const nw = img.naturalWidth || img.width;
    const nh = img.naturalHeight || img.height;
    if (!nw || !nh) return fallback;
    const longest = Math.max(nw, nh);
    const scale = longest > maxDim ? maxDim / longest : 1;
    // PNG piccolo (screenshot/etichette): non ricomprimere se già leggero
    if (scale === 1 && (origMime === 'image/png' ? base64Bytes(original) <= 500_000 : file.size <= 700_000)) {
      return { dataUrl: original, mime: origMime, size: base64Bytes(original) || file.size, width: nw, height: nh };
    }
    const w = Math.max(1, Math.round(nw * scale));
    const h = Math.max(1, Math.round(nh * scale));
    const canvas = document.createElement('canvas');
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext('2d');
    if (!ctx) return fallback;
    // Sfondo bianco per eventuali PNG con trasparenza convertiti in JPEG
    ctx.fillStyle = '#ffffff';
    ctx.fillRect(0, 0, w, h);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, 0, 0, w, h);
    const keepPng = origMime === 'image/png' && scale === 1;
    const mime = keepPng ? 'image/png' : 'image/jpeg';
    const dataUrl = keepPng ? canvas.toDataURL('image/png') : canvas.toDataURL('image/jpeg', quality);
    if (!dataUrl || dataUrl.length < 32) return fallback;
    return { dataUrl, mime, size: base64Bytes(dataUrl), width: w, height: h };
  } catch {
    return fallback;
  }
}
