import React, { useMemo } from 'react';
import QRCode from 'qrcode';

interface QrCodeSvgProps {
  value: string;
  size?: number;
  className?: string;
}

/**
 * Generates a real, ISO/IEC 18004 scannable QR code SVG synchronously.
 * Readable by phone cameras AND our Organizer Gate jsQR webcam turnstile!
 */
export const QrCodeSvg: React.FC<QrCodeSvgProps> = ({ value, size = 76, className = '' }) => {
  const matrix = useMemo(() => {
    try {
      const qr = QRCode.create(value || 'STAGEPASS', { errorCorrectionLevel: 'M' });
      const dim = qr.modules.size;
      const data = qr.modules.data;
      const cells: Array<{ x: number; y: number }> = [];
      for (let y = 0; y < dim; y++) {
        for (let x = 0; x < dim; x++) {
          if (data[y * dim + x]) {
            cells.push({ x, y });
          }
        }
      }
      return { dim, cells };
    } catch {
      return { dim: 21, cells: [] };
    }
  }, [value]);

  const quiet = 2;
  const total = matrix.dim + quiet * 2;

  return (
    <svg
      width={size}
      height={size}
      viewBox={`0 0 ${total} ${total}`}
      shapeRendering="crispEdges"
      className={className}
      aria-label={`QR code for ${value}`}
    >
      <rect x={0} y={0} width={total} height={total} rx={1.5} fill="#FFFFFF" />
      {matrix.cells.map((c, idx) => (
        <rect key={idx} x={c.x + quiet} y={c.y + quiet} width={1} height={1} fill="#09090B" />
      ))}
    </svg>
  );
};
