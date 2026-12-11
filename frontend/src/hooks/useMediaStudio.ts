import React, { useRef, useState } from 'react';
import type { GalleryItem, ImageModel, MediaJobStatus } from '../types';
import type { ApiUrlResolver } from '../lib/api';
import { ensureNotificationPermission, notifyCompletion } from '../lib/notifications';
import { rememberMediaTicket, withApiToken } from '../lib/server';

export function useMediaStudio(
  getApi: ApiUrlResolver,
  serverGpuName: string,
  setActiveTab: (tab: 'chat' | 'media' | 'projects' | 'settings') => void,
) {
  const [imageModels, setImageModels] = useState<ImageModel[]>([]);
  const [selectedImageModel, setSelectedImageModel] = useState<string>('FLUX.2-klein-9B');
  const [imagePrompt, setImagePrompt] = useState<string>('');
  const [aspectRatio, setAspectRatio] = useState<'1:1' | '16:9' | '9:16' | '4:3' | '3:4'>('1:1');
  const [mediaSteps, setMediaSteps] = useState<number>(20);
  const [mediaGuidance, setMediaGuidance] = useState<number>(4.0);
  const [mediaSeed, setMediaSeed] = useState<string>('');
  const [mediaJob, setMediaJob] = useState<MediaJobStatus>({
    status: 'idle',
    progress_pct: 0,
    message: '',
  });
  const [gallery, setGallery] = useState<GalleryItem[]>([]);
  const [selectedGalleryItem, setSelectedGalleryItem] = useState<GalleryItem | null>(null);
  const [showAdvancedMedia, setShowAdvancedMedia] = useState(false);
  const [loadingGallery, setLoadingGallery] = useState(false);
  const [inputImage, setInputImage] = useState<string | null>(null);
  const [inputImageName, setInputImageName] = useState<string | null>(null);
  const [inputImageDenoise, setInputImageDenoise] = useState<number>(1.0);
  // Fase 5.3: inpainting — maschera (bianco = zona da rigenerare)
  const [maskImage, setMaskImage] = useState<string | null>(null);
  const [maskImageName, setMaskImageName] = useState<string | null>(null);
  const maskInputRef = useRef<HTMLInputElement | null>(null);
  const [isEnhancingPrompt, setIsEnhancingPrompt] = useState(false);
  const [copiedError, setCopiedError] = useState(false);
  const [loras, setLoras] = useState<Array<{ id: string; name: string; filename: string; size_mb: number }>>([]);
  const [selectedLora, setSelectedLora] = useState<string>('');
  const [loraScale, setLoraScale] = useState<number>(0.8);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const mediaDoneNotifiedRef = useRef(false);

  const mergeScannedDiffusionModels = (diffusionModels: any[]) => {
    setImageModels(prev => {
      const existingIds = new Set(prev.map(p => p.id));
      const newScanned = diffusionModels
        .filter((m: any) => !existingIds.has(m.name) && !existingIds.has(m.path))
        .map((m: any) => ({
          id: m.path,
          name: m.name.replace(/\.(safetensors|ckpt)$/i, ''),
          badge: 'Locale',
          family: 'Rilevato',
          description: `Pesi rilevati sul disco (${m.size_gb} GB): ${m.path}`,
          vram_mb: Math.round(m.size_gb * 1024),
          default_steps: 20,
          default_guidance: 4.0,
          recommended: false,
          tags: ['Locale', 'Auto-Scan'],
          is_cached: true,
          cached_gb: m.size_gb,
          total_gb: m.size_gb,
          cache_pct: 100,
        }));
      return [...prev, ...newScanned];
    });
  };

  const fetchImageModels = async () => {
    try {
      const [mRes, lRes] = await Promise.all([
        fetch(getApi('/api/media/models')),
        fetch(getApi('/api/media/loras')).catch(() => null),
      ]);
      if (mRes.ok) {
        const data = await mRes.json();
        if (data.models && data.models.length > 0) {
          setImageModels(data.models);
        }
      }
      if (lRes && lRes.ok) {
        const lData = await lRes.json();
        setLoras(lData.loras || []);
      }
    } catch (e) {
      console.error('Errore caricamento modelli immagine:', e);
    }
  };

  const fetchGallery = async () => {
    try {
      setLoadingGallery(true);
      const res = await fetch(getApi('/api/media/gallery'));
      if (res.ok) {
        const data = await res.json();
        setGallery(data.images || []);
        // Spec Fase 1.4: memorizza i ticket HMAC per gli <img> della galleria
        for (const img of data.images || []) {
          if (img?.filename && img?.file_ticket) {
            rememberMediaTicket(img.filename, img.file_ticket, img.file_ticket_expires_at || 0);
          }
        }
      }
    } catch (e) {
      console.error('Errore caricamento galleria:', e);
    } finally {
      setLoadingGallery(false);
    }
  };

  const pollMediaStatus = async () => {
    try {
      const res = await fetch(getApi('/api/media/status'));
      if (res.ok) {
        const data: MediaJobStatus = await res.json();
        setMediaJob(data);
        if (data.status === 'done') {
          fetchGallery();
          if (!mediaDoneNotifiedRef.current) {
            mediaDoneNotifiedRef.current = true;
            void notifyCompletion('Immagine pronta', data.message || 'La generazione in Media Studio è completata.');
          }
        } else if (data.status !== 'idle') {
          mediaDoneNotifiedRef.current = false;
        }
      }
    } catch (e) {
      console.error('Errore polling media status:', e);
    }
  };

  const handleImageUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = () => {
        setInputImage(reader.result as string);
        setInputImageName(file.name);
      };
      reader.readAsDataURL(file);
    }
  };

  const clearInputImage = () => {
    setInputImage(null);
    setInputImageName(null);
    setMaskImage(null);
    setMaskImageName(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = '';
    }
    if (maskInputRef.current) {
      maskInputRef.current.value = '';
    }
  };

  const handleMaskUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (file) {
      const reader = new FileReader();
      reader.onload = () => {
        setMaskImage(reader.result as string);
        setMaskImageName(file.name);
      };
      reader.readAsDataURL(file);
    }
  };

  const clearMaskImage = () => {
    setMaskImage(null);
    setMaskImageName(null);
    if (maskInputRef.current) {
      maskInputRef.current.value = '';
    }
  };

  const applyImageAsReference = (item: GalleryItem) => {
    setInputImage(withApiToken(getApi(item.url)));
    setInputImageName(item.filename);
    setSelectedGalleryItem(null);
    setActiveTab('media');
    window.scrollTo({ top: 0, behavior: 'smooth' });
  };

  const handleEnhancePrompt = async () => {
    if (!imagePrompt.trim() || isEnhancingPrompt) return;
    try {
      setIsEnhancingPrompt(true);
      const res = await fetch(getApi('/api/media/enhance-prompt'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ prompt: imagePrompt.trim(), target_model: selectedImageModel }),
      });
      if (res.ok) {
        const data = await res.json();
        if (data.enhanced_prompt) {
          setImagePrompt(data.enhanced_prompt);
        }
      } else {
        const err = await res.json();
        alert(err.detail || 'Impossibile migliorare il prompt in questo momento.');
      }
    } catch (e) {
      console.error('Errore miglioramento prompt:', e);
    } finally {
      setIsEnhancingPrompt(false);
    }
  };

  const handleGenerateImage = async () => {
    if (!imagePrompt.trim()) return;
    void ensureNotificationPermission();
    try {
      const payload = {
        prompt: imagePrompt.trim(),
        model_id: selectedImageModel,
        aspect_ratio: aspectRatio,
        steps: mediaSteps,
        guidance: mediaGuidance,
        seed: mediaSeed.trim() ? parseInt(mediaSeed.trim()) : null,
        input_image: inputImage,
        denoise: inputImage ? inputImageDenoise : 1.0,
        mask_image: inputImage && maskImage ? maskImage : null,
        lora: selectedLora || null,
        lora_scale: selectedLora ? loraScale : null,
      };
      setMediaJob({
        status: 'swapping_vram',
        progress_pct: 10,
        message: maskImage && inputImage
          ? `Inizializzazione inpainting su ${serverGpuName}...`
          : inputImage
          ? `Inizializzazione modifica immagine su ${serverGpuName}...`
          : `Inizializzazione VRAM ${serverGpuName}...`,
      });
      const res = await fetch(getApi('/api/media/generate'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      if (!res.ok) {
        const err = await res.json();
        alert(err.detail || 'Errore durante la richiesta di generazione');
      }
    } catch (e) {
      console.error('Errore generazione immagine:', e);
    }
  };

  const handleCancelMedia = async () => {
    try {
      await fetch(getApi('/api/media/cancel'), { method: 'POST' });
      setMediaJob({ status: 'idle', progress_pct: 0, message: 'Operazione annullata.' });
    } catch (e) {
      console.error('Errore annullamento operazione media:', e);
    }
  };

  const handleDeleteGalleryItem = async (imgId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!confirm('Vuoi eliminare questa immagine dalla galleria?')) return;
    try {
      const res = await fetch(getApi(`/api/media/gallery/${imgId}`), {
        method: 'DELETE',
      });
      if (res.ok) {
        if (selectedGalleryItem?.id === imgId) {
          setSelectedGalleryItem(null);
        }
        fetchGallery();
      }
    } catch (e) {
      console.error('Errore eliminazione immagine:', e);
    }
  };

  return {
    imageModels,
    setImageModels,
    selectedImageModel,
    setSelectedImageModel,
    imagePrompt,
    setImagePrompt,
    aspectRatio,
    setAspectRatio,
    mediaSteps,
    setMediaSteps,
    mediaGuidance,
    setMediaGuidance,
    mediaSeed,
    setMediaSeed,
    mediaJob,
    setMediaJob,
    gallery,
    selectedGalleryItem,
    setSelectedGalleryItem,
    showAdvancedMedia,
    setShowAdvancedMedia,
    loadingGallery,
    inputImage,
    setInputImage,
    inputImageName,
    setInputImageName,
    inputImageDenoise,
    setInputImageDenoise,
    maskImage,
    maskImageName,
    maskInputRef,
    handleMaskUpload,
    clearMaskImage,
    isEnhancingPrompt,
    copiedError,
    setCopiedError,
    loras,
    selectedLora,
    setSelectedLora,
    loraScale,
    setLoraScale,
    fileInputRef,
    fetchImageModels,
    mergeScannedDiffusionModels,
    fetchGallery,
    pollMediaStatus,
    handleImageUpload,
    clearInputImage,
    applyImageAsReference,
    handleEnhancePrompt,
    handleGenerateImage,
    handleCancelMedia,
    handleDeleteGalleryItem,
  };
}
