import {
  executeWebLlmStreamWithEngine,
  type WebLlmEngineLike,
  type WebLlmStreamOutcome,
} from './webllmStream';

export type { WebLlmStreamOutcome } from './webllmStream';

export interface ClientHardwareInfo {
  name: string;
  short: string;
  type: string;
  npu: string;
  tag: string;
  gpuRenderer: string | null;
  ramGb: number;
  webgpuSupported: boolean;
  hasFp16: boolean;
  secureContext: boolean;
  detectionSource: 'android-native' | 'client-hints' | 'webgl-gpu' | 'user-agent';
}

export interface WebLlmModelSpec {
  id: string;
  webllmId: string;
  name: string;
  sizeGb: number;
  vramMb: number;
}

export const WEBLLM_DEVICE_MODELS: WebLlmModelSpec[] = [
  {
    id: 'qwen2.5-3b-local',
    webllmId: 'Qwen2.5-3B-Instruct-q4f16_1-MLC',
    name: 'Qwen 2.5 3B Mobile WebGPU',
    sizeGb: 1.9,
    vramMb: 2400,
  },
  {
    id: 'gemma-2-4b-it-local',
    webllmId: 'gemma-2-2b-it-q4f16_1-MLC',
    name: 'Gemma 2 2B On-Device WebGPU',
    sizeGb: 1.5,
    vramMb: 2048,
  },
  {
    id: 'llama-3.2-3b-local',
    webllmId: 'Llama-3.2-3B-Instruct-q4f16_1-MLC',
    name: 'Llama 3.2 3B Mobile WebGPU',
    sizeGb: 1.9,
    vramMb: 2400,
  },
];

const MODEL_CODE_MAP: Record<string, string> = {
  'SM-S938': 'Samsung Galaxy S25 Ultra',
  'SM-S936': 'Samsung Galaxy S25+',
  'SM-S931': 'Samsung Galaxy S25',
  'SM-S928': 'Samsung Galaxy S24 Ultra',
  'SM-S926': 'Samsung Galaxy S24+',
  'SM-S921': 'Samsung Galaxy S24',
  'SM-S918': 'Samsung Galaxy S23 Ultra',
  'SM-F956': 'Samsung Galaxy Z Fold6',
  'SM-F946': 'Samsung Galaxy Z Fold5',
};

function prettifyDeviceModel(rawModel?: string | null): string | null {
  if (!rawModel) return null;
  const trimmed = rawModel.trim();
  if (!trimmed || trimmed === 'K') return null;
  for (const [prefix, friendly] of Object.entries(MODEL_CODE_MAP)) {
    if (trimmed.toUpperCase().startsWith(prefix)) {
      return friendly;
    }
  }
  return trimmed;
}

function getWebGLRendererString(): string | null {
  try {
    const canvas = document.createElement('canvas');
    const gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
    if (!gl) return null;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    if (ext) {
      const renderer = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      if (renderer && typeof renderer === 'string') {
        return renderer.replace(/ANGLE \((.*)\)/i, '$1').trim();
      }
    }
    const base = gl.getParameter(gl.RENDERER);
    return typeof base === 'string' ? base : null;
  } catch {
    return null;
  }
}

export async function detectClientHardware(): Promise<ClientHardwareInfo> {
  const ua = typeof navigator !== 'undefined' ? navigator.userAgent : '';
  const secureContext = typeof window !== 'undefined' ? Boolean(window.isSecureContext) : false;
  const gpuRenderer = typeof document !== 'undefined' ? getWebGLRendererString() : null;
  let webgpuSupported = false;
  let hasFp16 = false;
  let webgpuName: string | null = null;

  try {
    const gpuAny = (navigator as any).gpu;
    if (gpuAny && typeof gpuAny.requestAdapter === 'function') {
      const adapter = await gpuAny.requestAdapter({ powerPreference: 'high-performance' });
      if (adapter) {
        webgpuSupported = true;
        hasFp16 = Boolean(adapter.features && adapter.features.has('shader-f16'));
        const info = adapter.info || (typeof adapter.requestAdapterInfo === 'function' ? await adapter.requestAdapterInfo() : null);
        if (info?.description || info?.architecture || info?.vendor) {
          webgpuName = [info.vendor, info.architecture || info.description].filter(Boolean).join(' ').trim();
        }
      }
    }
  } catch {
    // WebGPU non disponibile o bloccato in contesto non HTTPS
  }

  // 1) Bridge nativo APK Android (MainActivity.OmniLocalDevice)
  try {
    const nativeBridge = (window as any).OmniLocalDevice;
    if (nativeBridge && typeof nativeBridge.getDeviceInfo === 'function') {
      const parsed = JSON.parse(nativeBridge.getDeviceInfo() || '{}');
      const friendly = prettifyDeviceModel(parsed.model);
      const devName = friendly || [parsed.manufacturer, parsed.model].filter(Boolean).join(' ').trim() || 'Android Device';
      const ramGb = Number(parsed.totalRamGb) || 12;
      const soc = parsed.socModel || parsed.hardware || '';
      const gpuTag = webgpuName || gpuRenderer || soc || 'Local NPU / GPU';
      return {
        name: devName,
        short: friendly ? friendly.replace('Samsung ', '') : devName,
        type: webgpuSupported ? `WebGPU (${gpuTag})` : `Android NPU / RAM (${gpuTag})`,
        npu: soc ? `${soc}${gpuRenderer ? ' • ' + gpuRenderer : ''}` : gpuTag,
        tag: `${devName} • ${ramGb} GB`,
        gpuRenderer: webgpuName || gpuRenderer,
        ramGb,
        webgpuSupported,
        hasFp16,
        secureContext,
        detectionSource: 'android-native',
      };
    }
  } catch {
    // Continua con API browser
  }

  const navAny = navigator as any;
  let hintModel: string | null = null;
  let hintPlatform = '';
  try {
    if (navAny?.userAgentData && typeof navAny.userAgentData.getHighEntropyValues === 'function') {
      const he = await navAny.userAgentData.getHighEntropyValues(['model', 'platform', 'platformVersion']);
      hintModel = prettifyDeviceModel(he.model);
      hintPlatform = he.platform || '';
    }
  } catch {
    // Client Hints non disponibili
  }

  const browserMem = Number(navAny?.deviceMemory) || 0;
  const isAndroid = /Android/i.test(ua) || /Android/i.test(hintPlatform);
  const isIOS = /iPhone|iPad|iPod/i.test(ua);
  const effGpu = webgpuName || gpuRenderer;

  if (isAndroid) {
    const inferredFlagship =
      hintModel ||
      (effGpu && /Adreno.*830/i.test(effGpu) ? 'Android Flagship (Snapdragon 8 Elite)' : null);
    const devName = inferredFlagship || 'Android Device';
    const ramGb = browserMem >= 8 && effGpu && /Adreno.*830/i.test(effGpu) ? 12 : (browserMem >= 4 ? browserMem : 12);
    return {
      name: devName,
      short: hintModel ? hintModel.replace('Samsung ', '') : (effGpu && /Adreno.*830/i.test(effGpu) ? 'Snapdragon 8 Elite' : 'Android'),
      type: webgpuSupported ? `RAM Unificata • WebGPU` : (effGpu ? `RAM Unificata • ${effGpu.replace('(TM) ', '')}` : 'RAM Unificata / NPU'),
      npu: effGpu || 'Acceleratore Mobile',
      tag: `${devName}${effGpu ? ' • ' + effGpu.split(',')[0].slice(0, 22) : ''}`,
      gpuRenderer: effGpu,
      ramGb,
      webgpuSupported,
      hasFp16,
      secureContext,
      detectionSource: hintModel ? 'client-hints' : (effGpu ? 'webgl-gpu' : 'user-agent'),
    };
  }

  if (isIOS) {
    return {
      name: hintModel || 'Apple iOS',
      short: 'iOS',
      type: webgpuSupported ? 'WebGPU Apple GPU' : 'Apple Neural Engine',
      npu: effGpu || 'Neural Engine / RAM',
      tag: hintModel || 'iOS Local',
      gpuRenderer: effGpu,
      ramGb: browserMem >= 4 ? browserMem : 8,
      webgpuSupported,
      hasFp16,
      secureContext,
      detectionSource: effGpu ? 'webgl-gpu' : 'user-agent',
    };
  }

  return {
    name: hintModel || (effGpu ? `Web Client (${effGpu.slice(0, 26)})` : 'Local Device'),
    short: 'On-Device',
    type: webgpuSupported ? `WebGPU (${effGpu || 'Browser'})` : 'Browser / CPU On-Device',
    npu: effGpu || 'Browser Acceleration',
    tag: webgpuSupported ? 'Local WebGPU' : 'On-Device',
    gpuRenderer: effGpu,
    ramGb: browserMem >= 4 ? browserMem : 12,
    webgpuSupported,
    hasFp16,
    secureContext,
    detectionSource: effGpu ? 'webgl-gpu' : 'user-agent',
  };
}

let _cachedEngine: any = null;
let _cachedWebLlmId: string | null = null;

export function resetWebLlmEngine(): void {
  _cachedEngine = null;
  _cachedWebLlmId = null;
}

export function resolveWebLlmSpec(selectedModelId: string): WebLlmModelSpec {
  return WEBLLM_DEVICE_MODELS.find(m => m.id === selectedModelId) || WEBLLM_DEVICE_MODELS[0];
}

export async function runWebLlmStream(opts: {
  selectedModelId: string;
  messages: Array<{ role: 'system' | 'user' | 'assistant'; content: string }>;
  temperature?: number;
  maxTokens?: number;
  onProgress: (msg: string) => void;
  onDelta: (delta: string) => void;
  signal?: AbortSignal;
}): Promise<WebLlmStreamOutcome> {
  const spec = resolveWebLlmSpec(opts.selectedModelId);
  return executeWebLlmStreamWithEngine(
    {
      ...opts,
      onDeviceLost: () => {
        resetWebLlmEngine();
      },
    },
    async onProgress => {
    if (typeof navigator === 'undefined' || !(navigator as any).gpu) {
      throw new Error(
        typeof window !== 'undefined' && !window.isSecureContext
          ? 'WebGPU requires HTTPS (open Omniko via Tailscale HTTPS or the Android APK to run models on-device).'
          : 'WebGPU is not supported in this browser.'
      );
    }

    if (!_cachedEngine || _cachedWebLlmId !== spec.webllmId) {
      onProgress(`Initializing on-device WebGPU (${spec.name})...`);
      const webllm = await import('@mlc-ai/web-llm');
      if (opts.signal?.aborted) {
        throw new DOMException('Aborted', 'AbortError');
      }
      _cachedEngine = await webllm.CreateMLCEngine(spec.webllmId, {
        initProgressCallback: (report: any) => {
          if (report?.text && !opts.signal?.aborted) {
            onProgress(`On-Device WebGPU: ${report.text}`);
          }
        },
      });
      _cachedWebLlmId = spec.webllmId;
    }

    return _cachedEngine as WebLlmEngineLike;
  });
}
