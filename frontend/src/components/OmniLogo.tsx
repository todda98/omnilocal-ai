/**
 * OmniLocal AI — stemma brand circolare ufficiale (anello toroidale luminoso
 * con nucleo esagonale neurale su disco trasparente).
 */
export function OmniLogo({ size = 24, className = '' }: { size?: number; className?: string }) {
  return (
    <img
      src="./icons/logo-circle.png"
      alt="OmniLocal AI"
      width={size}
      height={size}
      draggable={false}
      style={{ width: size, height: size }}
      className={`rounded-full object-contain select-none ${className}`.trim()}
    />
  );
}