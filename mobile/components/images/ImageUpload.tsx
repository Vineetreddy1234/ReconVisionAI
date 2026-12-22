import * as ImagePicker from "expo-image-picker";
import { ImageUp } from "lucide-react-native";
import { useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";

import { imagesApi, type UploadFile } from "../../services/images";
import type { InvestigationImage } from "../../types/image";
import { ApiError, errorText } from "../../utils/errors";
import { colors } from "../../utils/theme";
import { Button, ErrorBox, Notice, styles } from "../ui";

type UploadState =
  | { kind: "idle" }
  | { kind: "uploading"; name: string }
  | { kind: "done"; image: InvestigationImage }
  | { kind: "duplicate"; message: string }
  /** `retry`: the picked file, kept after a network/server failure so the user can send it again. */
  | { kind: "error"; message: string; retry: UploadFile | null };

// The web's file-input `accept` list. The backend checks the actual bytes; this only spares a pointless upload.
const ACCEPTED = ["image/jpeg", "image/png", "image/webp"];

interface ImageUploadProps {
  investigationId: number;
  disabledReason: string | null;
  onUploaded: (image: InvestigationImage) => Promise<unknown>;
}

/** Pick one image from the device and upload it (the web's ImageUpload). Validation and detection are the backend's. */
export function ImageUpload({ investigationId, disabledReason, onUploaded }: ImageUploadProps) {
  const inFlight = useRef(false); // blocks a second tap before the re-render disables the button
  const [state, setState] = useState<UploadState>({ kind: "idle" });
  const uploading = state.kind === "uploading";
  const disabled = uploading || disabledReason !== null;

  async function upload(file: UploadFile) {
    if (inFlight.current || disabledReason) return;
    inFlight.current = true;
    setState({ kind: "uploading", name: file.name });
    try {
      const image = await imagesApi.upload(investigationId, file);
      await onUploaded(image);
      setState({ kind: "done", image });
    } catch (err) {
      const message = errorText(err);
      const kind = err instanceof ApiError ? err.kind : "unknown";
      if (kind === "conflict") setState({ kind: "duplicate", message });
      else setState({ kind: "error", message, retry: kind === "network" || kind === "server" ? file : null });
    } finally {
      inFlight.current = false;
    }
  }

  async function pick() {
    if (disabled || inFlight.current) return;
    const result = await ImagePicker.launchImageLibraryAsync({
      mediaTypes: ["images"],
      allowsMultipleSelection: false,
      quality: 1,
      exif: false,
      // iOS: export HEIC photos as JPEG so the backend receives a supported format.
      preferredAssetRepresentationMode: ImagePicker.UIImagePickerPreferredAssetRepresentationMode.Compatible,
    });
    const asset = result.canceled ? undefined : result.assets[0];
    if (!asset) return;
    const type = asset.mimeType ?? asset.file?.type ?? "";
    if (type && !ACCEPTED.includes(type)) {
      setState({ kind: "error", message: "Unsupported image type. Choose a JPEG, PNG or WebP image.", retry: null });
      return;
    }
    const name = asset.fileName ?? asset.file?.name ?? `image.${type.replace("image/", "") || "jpg"}`;
    await upload(asset.file ? { kind: "blob", file: asset.file, name } : { kind: "uri", uri: asset.uri, name, type: type || "image/jpeg" });
  }

  return (
    <View style={{ gap: 10 }}>
      <Pressable
        accessibilityRole="button"
        accessibilityLabel="Upload an image"
        accessibilityHint="Choose an image from this device"
        accessibilityState={{ disabled, busy: uploading }}
        disabled={disabled}
        onPress={() => void pick()}
        style={({ pressed }) => [local.drop, disabled && { opacity: 0.6 }, pressed && { backgroundColor: colors.surface }]}
      >
        {uploading ? <ActivityIndicator color={colors.text} /> : <ImageUp color={colors.textMuted} size={24} />}
        <Text style={[styles.body, { textAlign: "center" }]} accessibilityLiveRegion="polite">
          {uploading ? `Uploading and analyzing ${state.name}...` : "Tap to choose an image"}
        </Text>
        <Text style={[styles.muted, { textAlign: "center" }]}>JPEG, PNG or WebP. Only upload images you are authorized to analyse.</Text>
      </Pressable>

      {disabledReason && <Notice tone="warning" title={disabledReason} />}
      {state.kind === "done" && (
        <Notice
          tone={state.image.status === "FAILED" ? "warning" : "success"}
          title={`Uploaded ${state.image.file_name}`}
          message={
            state.image.status === "FAILED"
              ? "Image processing failed. Please try another image."
              : state.image.face_count > 0
                ? `${state.image.face_count} face${state.image.face_count === 1 ? "" : "s"} detected.`
                : "No faces detected in this image."
          }
        />
      )}
      {state.kind === "duplicate" && <Notice tone="warning" title="Image already uploaded" message={state.message} />}
      {state.kind === "error" && (
        <>
          <ErrorBox title="Image not accepted" message={state.message} />
          {state.retry && (
            // The picked image stays selected: the user decides when to try again (never automatic).
            <Button label="Try again" variant="secondary" onPress={() => state.retry && void upload(state.retry)} />
          )}
        </>
      )}
    </View>
  );
}

const local = StyleSheet.create({
  drop: {
    alignItems: "center",
    gap: 8,
    paddingVertical: 24,
    paddingHorizontal: 16,
    borderWidth: 1,
    borderStyle: "dashed",
    borderColor: "#52525b",
    borderRadius: 12,
  },
});
