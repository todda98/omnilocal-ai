import { useState } from 'react';
import type { ConversationSummaryItem, MemoryItem } from '../types';
import type { ApiUrlResolver } from '../lib/api';

export function useMemories(getApi: ApiUrlResolver) {
  const [memories, setMemories] = useState<MemoryItem[]>([]);
  const [memorySummaries, setMemorySummaries] = useState<ConversationSummaryItem[]>([]);
  const [memoryFilter, setMemoryFilter] = useState('');
  const [newMemoryText, setNewMemoryText] = useState('');
  const [loadingMemories, setLoadingMemories] = useState(false);
  const [vectorStatus, setVectorStatus] = useState<{ neural_ready: boolean; neural_model: string; dim: number } | null>(null);
  const [reindexingProjects, setReindexingProjects] = useState(false);

  const fetchMemories = async () => {
    setLoadingMemories(true);
    try {
      const res = await fetch(getApi('/api/memories'));
      if (res.ok) {
        const data = await res.json();
        setMemories(Array.isArray(data.memories) ? data.memories : []);
        setMemorySummaries(Array.isArray(data.summaries) ? data.summaries : []);
        if (data.vector_status) setVectorStatus(data.vector_status);
      }
    } catch (e) {
      console.error('Errore fetch memories:', e);
    } finally {
      setLoadingMemories(false);
    }
  };

  const handleReindexProjectsMemory = async () => {
    setReindexingProjects(true);
    try {
      const res = await fetch(getApi('/api/memories/reindex-projects'), { method: 'POST' });
      if (res.ok) {
        await fetchMemories();
      }
    } catch (e) {
      console.error('Errore reindex progetti memoria:', e);
    } finally {
      setReindexingProjects(false);
    }
  };

  const handleAddMemory = async () => {
    const clean = newMemoryText.trim();
    if (!clean) return;
    try {
      const res = await fetch(getApi('/api/memories'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ content: clean, category: 'fact', scope: 'global', importance: 5 }),
      });
      if (res.ok) {
        setNewMemoryText('');
        await fetchMemories();
      }
    } catch (e) {
      console.error('Errore salvataggio memoria:', e);
    }
  };

  const handleDeleteMemory = async (memoryId: string) => {
    try {
      const res = await fetch(getApi(`/api/memories/${memoryId}`), { method: 'DELETE' });
      if (res.ok) {
        setMemories(prev => prev.filter(m => m.id !== memoryId));
      }
    } catch (e) {
      console.error('Errore eliminazione memoria:', e);
    }
  };

  const handleClearMemories = async () => {
    try {
      const res = await fetch(getApi('/api/memories'), { method: 'DELETE' });
      if (res.ok) {
        setMemories([]);
        setMemorySummaries([]);
      }
    } catch (e) {
      console.error('Errore reset memoria:', e);
    }
  };

  return {
    memories,
    memorySummaries,
    memoryFilter,
    setMemoryFilter,
    newMemoryText,
    setNewMemoryText,
    loadingMemories,
    vectorStatus,
    reindexingProjects,
    fetchMemories,
    handleReindexProjectsMemory,
    handleAddMemory,
    handleDeleteMemory,
    handleClearMemories,
  };
}
