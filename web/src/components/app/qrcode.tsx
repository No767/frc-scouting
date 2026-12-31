import { cn } from "cn";
import { QRCodeSVG } from "qrcode.react";

import beakleLogo from "@/assets/beakle.png";

interface QRCodeProps {
  value: string;
  className?: string;
}

const QR_IMAGE = {
  src: beakleLogo,
  height: 35,
  width: 35,
  excavate: true,
};

export function QRCode({ value, className }: Readonly<QRCodeProps>) {
  return (
    <QRCodeSVG
      value={value}
      size={300}
      level="M"
      imageSettings={QR_IMAGE}
      className={cn(
        "mx-auto h-auto w-full max-w-xs [&_image]:[clip-path:inset(0_round_2px)]",
        className,
      )}
    />
  );
}
