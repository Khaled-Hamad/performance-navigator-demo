"use client";

import { useEffect, useState } from "react";

let startup;

async function loadDemo(scripts) {
  for (const src of scripts) {
    await new Promise((resolve, reject) => {
      const script = document.createElement("script");
      script.src = src;
      script.onload = resolve;
      script.onerror = () => reject(new Error(`Unable to load demo script: ${src}`));
      document.body.appendChild(script);
    });
  }
}

export default function NavigatorRuntime({ scripts }) {
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let active = true;
    // The classic scripts bind document listeners once, after React hydrates.
    startup ??= loadDemo(scripts);
    startup.catch((error) => {
      if (active) {
        console.error(error);
        setFailed(true);
      }
    });
    return () => { active = false; };
  }, [scripts]);

  return failed ? <p className="state" role="alert">The demo could not start. Reload to try again.</p> : null;
}
