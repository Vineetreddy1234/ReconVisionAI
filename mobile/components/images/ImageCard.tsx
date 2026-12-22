import { Eye, ImageOff, Trash2 } from "lucide-react-native";
import { memo } from "react";
import { Image, type ImageResizeMode, type ImageStyle, Pressable, StyleSheet, Text, View } from "react-native";

import { useProtectedImage } from "../../hooks/useProtectedImage";
import type { InvestigationImage } from "../../types/image";
import { formatRelative, formatBytes } from "../../utils/format";
import { colors } from "../../utils/theme";
import { Badge, styles } from "../ui";

/** A protected investigation image (owner-only file endpoint), with loading and "unavailable" placeholders. */
export function ProtectedImage({
  investigationId,
  image,
  style,
  resizeMode = "contain",
}: {
  investigationId: number;
  image: InvestigationImage;
  style: ImageStyle;
  resizeMode?: ImageResizeMode;
}) {
  const { source, failed, onError } = useProtectedImage(investigationId, image.id);
  if (failed) {
    return (
      <View style={[style, local.placeholder]} accessibilityLabel="Preview unavailable">
        <ImageOff color={colors.textFaint} size={22} />
      </View>
    );
  }
  if (!source) {
    return (
      <View style={[style, local.placeholder]} accessibilityLabel="Loading preview...">
        <Text style={{ color: colors.zinc600, fontSize: 12 }}>Loading preview...</Text>
      </View>
    );
  }
  return (
    <Image
      source={source}
      onError={onError}
      style={style}
      resizeMode={resizeMode}
      resizeMethod="resize" // Android: decode at the displayed size, not the full resolution
      accessibilityLabel={image.file_name}
    />
  );
}

const plural = (count: number) => `${count} face${count === 1 ? "" : "s"} detected`;

/** The backend's processing state, in the web's words. Detection means "face-like region", never identification. */
export function ImageProcessingStatus({ image }: { image: InvestigationImage }) {
  if (image.status === "PENDING" || image.status === "PROCESSING") return <Badge label="Analyzing image..." tone="warning" />;
  if (image.status === "FAILED") {
    return (
      <View style={{ gap: 4 }}>
        <Badge label="Processing failed" tone="danger" />
        <Text style={styles.muted}>{image.processing_error ?? "Image processing failed."}</Text>
      </View>
    );
  }
  return <Badge label={image.face_count > 0 ? plural(image.face_count) : "No faces detected"} tone={image.face_count > 0 ? "success" : "neutral"} />;
}

interface ImageCardProps {
  investigationId: number;
  image: InvestigationImage;
  onView: (image: InvestigationImage) => void;
  onDelete: (image: InvestigationImage) => void;
}

/** One uploaded image (the web's ImageCard): preview, technical metadata, processing state, View faces, Delete. */
export const ImageCard = memo(function ImageCard({ investigationId, image, onView, onDelete }: ImageCardProps) {
  const ready = image.status === "READY";
  return (
    <View style={[styles.card, { padding: 0, overflow: "hidden" }]} accessibilityLabel={`Image ${image.file_name}`}>
      <ProtectedImage investigationId={investigationId} image={image} style={local.preview} />
      <View style={{ padding: 14, gap: 8 }}>
        <Text style={[styles.body, { fontWeight: "600" }]} numberOfLines={1}>
          {image.file_name}
        </Text>
        <Text style={styles.muted}>
          {image.width && image.height ? `${image.width} × ${image.height}` : "—"} · {formatBytes(image.file_size)} ·{" "}
          {image.mime_type.replace("image/", "").toUpperCase()}
        </Text>
        <ImageProcessingStatus image={image} />
        <Text style={styles.muted}>Uploaded {formatRelative(image.created_at)}</Text>
        <View style={local.actions}>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`View faces in ${image.file_name}`}
            accessibilityState={{ disabled: !ready }}
            disabled={!ready}
            onPress={() => onView(image)}
            style={({ pressed }) => [local.action, local.secondary, { flex: 1 }, !ready && styles.buttonDisabled, pressed && styles.buttonPressed]}
          >
            <Eye color={colors.text} size={16} />
            <Text style={local.actionText}>View faces</Text>
          </Pressable>
          <Pressable
            accessibilityRole="button"
            accessibilityLabel={`Delete ${image.file_name}`}
            onPress={() => onDelete(image)}
            style={({ pressed }) => [local.action, pressed && styles.buttonPressed]}
          >
            <Trash2 color={colors.textMuted} size={16} />
            <Text style={[local.actionText, { color: colors.textMuted }]}>Delete</Text>
          </Pressable>
        </View>
      </View>
    </View>
  );
});

const local = StyleSheet.create({
  preview: { width: "100%", aspectRatio: 4 / 3, backgroundColor: colors.zinc950 },
  placeholder: { alignItems: "center", justifyContent: "center" },
  actions: { flexDirection: "row", gap: 8, marginTop: 4 },
  action: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    minHeight: 44,
    paddingHorizontal: 14,
    borderRadius: 8,
  },
  // The web's secondary "View faces" and ghost "Delete" buttons.
  secondary: { backgroundColor: colors.surfaceStrong, borderWidth: 1, borderColor: colors.border },
  actionText: { color: colors.text, fontSize: 14, fontWeight: "500" },
});
