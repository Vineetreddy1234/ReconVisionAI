import type { DetectedFace } from "../../types/image";

interface FaceOverlayProps {
  src: string;
  alt: string;
  /** Original image size; face boxes are stored in these pixel coordinates. */
  width: number;
  height: number;
  faces: DetectedFace[];
}

/**
 * The image with its stored face boxes drawn on top. Boxes are positioned as percentages of the
 * original dimensions, so they stay aligned at any displayed size.
 */
export default function FaceOverlay({ src, alt, width, height, faces }: FaceOverlayProps) {
  return (
    <div className="relative w-full overflow-hidden rounded-lg border border-line bg-zinc-950" style={{ aspectRatio: `${width} / ${height}` }}>
      <img src={src} alt={alt} className="absolute inset-0 h-full w-full object-fill" />
      {faces.map((face) => (
        <div
          key={face.id}
          data-testid="face-box"
          className="absolute rounded-sm border-2 border-emerald-300 shadow-[0_0_0_1px_rgba(0,0,0,0.6)]"
          style={{
            left: `${(face.x / width) * 100}%`,
            top: `${(face.y / height) * 100}%`,
            width: `${(face.width / width) * 100}%`,
            height: `${(face.height / height) * 100}%`,
          }}
          aria-label={`Face ${face.face_index}`}
        >
          <span className="absolute -top-5 left-0 whitespace-nowrap rounded bg-emerald-300 px-1 font-mono text-[10px] font-semibold text-zinc-950">
            FACE {face.face_index}
          </span>
        </div>
      ))}
    </div>
  );
}
