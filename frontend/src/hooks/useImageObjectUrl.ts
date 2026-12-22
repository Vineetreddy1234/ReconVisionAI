import { useEffect, useState } from "react";

import { imagesApi } from "../services/images";

/** Loads an image through the authenticated API and exposes it as a short-lived object URL. */
export function useImageObjectUrl(investigationId: number, imageId: number) {
  const [url, setUrl] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    let objectUrl: string | null = null;
    let current = true;
    setUrl(null);
    setFailed(false);
    imagesApi
      .file(investigationId, imageId)
      .then((blob) => {
        if (!current) return;
        objectUrl = URL.createObjectURL(blob);
        setUrl(objectUrl);
      })
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [investigationId, imageId]);

  return { url, failed };
}
