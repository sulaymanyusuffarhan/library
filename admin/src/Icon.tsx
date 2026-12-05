import React from "react";

/** Material Symbols (Rounded) inline icon. Usage: <Icon name="dashboard" /> */
export default function Icon({ name, size = 22, filled = false, className = "", title }: {
  name: string; size?: number; filled?: boolean; className?: string; title?: string;
}) {
  return (
    <span
      aria-hidden={title ? undefined : true}
      role={title ? "img" : undefined}
      title={title}
      className={`material-symbols-rounded icon ${filled ? "icon-filled" : ""} ${className}`}
      style={{ fontSize: size }}
    >
      {name}
    </span>
  );
}
