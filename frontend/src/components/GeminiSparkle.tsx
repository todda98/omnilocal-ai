export function GeminiSparkle({ spinning = false, size = 'md' }: { spinning?: boolean; size?: 'sm' | 'md' | 'lg' }) {
  const dim = size === 'lg' ? 'w-9 h-9' : size === 'sm' ? 'w-4 h-4' : 'w-6 h-6';
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      className={`${dim} shrink-0 ${spinning ? 'animate-spin' : ''}`}
      style={spinning ? { animationDuration: '2.4s' } : undefined}
    >
      <defs>
        <linearGradient id="geminiGrad" x1="0%" y1="0%" x2="100%" y2="100%">
          <stop offset="0%" stopColor="#2563EB" />
          <stop offset="55%" stopColor="#059669" />
          <stop offset="100%" stopColor="#D97706" />
        </linearGradient>
      </defs>
      <path
        d="M12 2C12.4 7.3 16.7 11.6 22 12C16.7 12.4 12.4 16.7 12 22C11.6 16.7 7.3 12.4 2 12C7.3 11.6 11.6 7.3 12 2Z"
        fill="url(#geminiGrad)"
      />
    </svg>
  );
}
