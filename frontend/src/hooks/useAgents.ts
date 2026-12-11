import { useCallback, useEffect, useState } from 'react';
import type { AgentRun, CustomAgent } from '../types';
import type { ApiUrlResolver } from '../lib/api';

export interface AgentFormState {
  name: string;
  purpose: string;
  tasks: string;
  schedule: 'off' | 'daily' | 'weekly';
  schedule_time: string;
  schedule_day: number;
  access_level: 'sandbox' | 'standard' | 'full';
}

export const EMPTY_AGENT_FORM: AgentFormState = {
  name: '',
  purpose: '',
  tasks: '',
  schedule: 'off',
  schedule_time: '08:00',
  schedule_day: 1,
  access_level: 'standard',
};

export function useAgents(getApi: ApiUrlResolver) {
  const [agents, setAgents] = useState<CustomAgent[]>([]);
  const [runs, setRuns] = useState<AgentRun[]>([]);
  const [loading, setLoading] = useState(false);
  const [runningId, setRunningId] = useState<string | null>(null);
  const [error, setError] = useState('');

  const fetchAgents = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(getApi('/api/agents'));
      if (res.ok) setAgents(await res.json());
    } catch (e) {
      console.error('Errore fetch agenti:', e);
    } finally {
      setLoading(false);
    }
  }, [getApi]);

  const fetchRuns = useCallback(async () => {
    try {
      const res = await fetch(getApi('/api/agents/runs?limit=50'));
      if (res.ok) setRuns(await res.json());
    } catch (e) {
      console.error('Errore fetch run agenti:', e);
    }
  }, [getApi]);

  useEffect(() => {
    void fetchAgents();
    void fetchRuns();
  }, [fetchAgents, fetchRuns]);

  const saveAgent = async (form: AgentFormState, editingId: string | null): Promise<boolean> => {
    setError('');
    const tasks = form.tasks
      .split('\n')
      .map(t => t.trim())
      .filter(Boolean);
    const body = {
      name: form.name.trim(),
      purpose: form.purpose.trim(),
      tasks,
      schedule: form.schedule,
      schedule_time: form.schedule_time,
      schedule_day: form.schedule_day,
      access_level: form.access_level,
    };
    try {
      const res = await fetch(
        getApi(editingId ? `/api/agents/${editingId}` : '/api/agents'),
        {
          method: editingId ? 'PUT' : 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(body),
        },
      );
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        setError(typeof data?.detail === 'string' ? data.detail : 'Salvataggio fallito');
        return false;
      }
      await fetchAgents();
      return true;
    } catch (e) {
      console.error('Errore salvataggio agente:', e);
      setError('Errore di rete');
      return false;
    }
  };

  const toggleEnabled = async (agent: CustomAgent) => {
    try {
      const res = await fetch(getApi(`/api/agents/${agent.id}`), {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ enabled: !agent.enabled }),
      });
      if (res.ok) await fetchAgents();
    } catch (e) {
      console.error('Errore toggle agente:', e);
    }
  };

  const deleteAgent = async (agentId: string) => {
    try {
      const res = await fetch(getApi(`/api/agents/${agentId}`), { method: 'DELETE' });
      if (res.ok) {
        setAgents(prev => prev.filter(a => a.id !== agentId));
        setRuns(prev => prev.filter(r => r.agent_id !== agentId));
      }
    } catch (e) {
      console.error('Errore eliminazione agente:', e);
    }
  };

  const runAgent = async (agentId: string) => {
    setRunningId(agentId);
    setError('');
    try {
      const res = await fetch(getApi(`/api/agents/${agentId}/run`), { method: 'POST' });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        setError(typeof data?.detail === 'string' ? data.detail : 'Esecuzione fallita');
      }
      await fetchRuns();
      await fetchAgents();
    } catch (e) {
      console.error('Errore esecuzione agente:', e);
      setError('Errore di rete');
    } finally {
      setRunningId(null);
    }
  };

  return {
    agents,
    runs,
    loading,
    runningId,
    error,
    setError,
    fetchAgents,
    fetchRuns,
    saveAgent,
    toggleEnabled,
    deleteAgent,
    runAgent,
  };
}