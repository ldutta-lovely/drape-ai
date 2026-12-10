interface QualityRingProps {
  score: number;
  maxScore?: number;
  /** Progress 0..1 driving ring fill and numeric count-up. */
  progress?: number;
  size?: number;
}

export function QualityRing({ score, maxScore = 5, progress = 1, size = 76 }: QualityRingProps) {
  const clampedProgress = Math.min(1, Math.max(0, progress));
  const strokeWidth = 6;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const targetRatio = Math.min(1, Math.max(0, score / maxScore));
  const animatedRatio = targetRatio * clampedProgress;
  const dashOffset = circumference * (1 - animatedRatio);
  const displayScore = (score * clampedProgress).toFixed(1);

  const ringColor = score >= 4 ? '#8FA58B' : score >= 3 ? '#E9A93B' : '#B5473A';

  return (
    <div className="relative inline-flex shrink-0 items-center justify-center" style={{ width: size, height: size }}>
      <svg
        width={size}
        height={size}
        viewBox={`0 0 ${size} ${size}`}
        role="img"
        aria-label={`Overall estimated quality ${score.toFixed(1)} out of ${maxScore.toFixed(1)}`}
        className="-rotate-90"
      >
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke="#EAE3D5"
          strokeWidth={strokeWidth}
        />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={ringColor}
          strokeWidth={strokeWidth}
          strokeLinecap="round"
          strokeDasharray={circumference}
          strokeDashoffset={dashOffset}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
        <span className="font-editorial tabular-nums text-lg leading-none font-bold text-[#1B1F3B]">
          {displayScore}
        </span>
        <span className="tabular-nums font-mono text-[9px] font-medium text-[#5C6577]">
          /{maxScore.toFixed(0)}
        </span>
      </div>
    </div>
  );
}
