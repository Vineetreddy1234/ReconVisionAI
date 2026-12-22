import { useEffect, useMemo, useState } from "react";
import { type ImageURISource, Platform } from "react-native";

import { imagesApi } from "../services/images";

// Expo web: one authenticated download and one object URL per image while anything shows it (the card and the
// full-screen viewer share it), revoked when the last user unmounts. Memory only; nothing is written anywhere.
type Shared = { refs: number; url: Promise<string> };
const shared = new Map<string, Shared>();

function acquire(key: string, load: () => Promise<Blob>): Promise<string> {
  let entry = shared.get(key);
  if (!entry) {
    const url = load().then((blob) => URL.createObjectURL(blob));
    entry = { refs: 0, url };
    shared.set(key, entry);
    url.catch(() => {
      if (shared.get(key) === entry) shared.delete(key); // a later attempt downloads again
    });
  }
  entry.refs += 1;
  return entry.url;
}

function release(key: string) {
  const entry = shared.get(key);
  if (!entry || --entry.refs > 0) return;
  shared.delete(key);
  entry.url.then((url) => URL.revokeObjectURL(url)).catch(() => undefined);
}

/**
 * A protected investigation image as an <Image> source. Native: the platform loader fetches it with the bearer
 * header. Expo web (an <img> cannot send headers): fetched with the token and shown through an object URL shared by
 * everything showing that image, revoked when the last one unmounts. The storage itself is never public; nothing here
 * is logged.
 */
export function useProtectedImage(investigationId: number, imageId: number) {
  const native = Platform.OS !== "web";
  const [webUri, setWebUri] = useState<string | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    setFailed(false);
    if (native) return;
    const key = `${investigationId}:${imageId}`;
    let current = true;
    setWebUri(null);
    acquire(key, () => imagesApi.file(investigationId, imageId))
      .then((url) => current && setWebUri(url))
      .catch(() => current && setFailed(true));
    return () => {
      current = false;
      release(key);
    };
  }, [native, investigationId, imageId]);

  // One stable source object per image, so re-renders don't make the native loader fetch it again.
  const nativeSource = useMemo(() => (native ? imagesApi.fileSource(investigationId, imageId) : null), [native, investigationId, imageId]);
  const source: ImageURISource | null = native ? nativeSource : webUri ? { uri: webUri } : null;
  return { source, failed: failed || (native && !source), onError: () => setFailed(true) };
}
