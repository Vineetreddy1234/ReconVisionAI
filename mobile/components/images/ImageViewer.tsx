import { X } from "lucide-react-native";
import { Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { useApiResource } from "../../hooks/useApiResource";
import { imagesApi } from "../../services/images";
import type { DetectedFace, InvestigationImage } from "../../types/image";
import { formatDateTime } from "../../utils/format";
import { colors, fonts } from "../../utils/theme";
import { Button, ErrorBox, LoadingState, styles } from "../ui";
import { ProtectedImage } from "./ImageCard";

interface ImageViewerProps {
  investigationId: number;
  image: InvestigationImage;
  onClose: () => void;
}

/** One image full-screen with its stored face boxes and per-face quality (the web's ImageViewer). */
export function ImageViewer({ investigationId, image, onClose }: ImageViewerProps) {
  const faces = useApiResource(() => imagesApi.faces(investigationId, image.id), [investigationId, image.id]);
  const count = faces.data?.length ?? 0;

  return (
    <Modal visible animationType="slide" presentationStyle="fullScreen" onRequestClose={onClose}>
      <SafeAreaView style={styles.screen}>
        <View style={local.header}>
          <Text style={[styles.body, { flex: 1, fontWeight: "600" }]} numberOfLines={1} accessibilityRole="header">
            {image.file_name}
          </Text>
          <Pressable accessibilityRole="button" accessibilityLabel="Close image" hitSlop={10} onPress={onClose}>
            <X color={colors.text} size={22} />
          </Pressable>
        </View>
        <ScrollView contentContainerStyle={{ padding: 20, gap: 14 }}>
          {faces.error ? (
            <>
              <ErrorBox title="Could not load this image" message={faces.error.message} />
              {faces.error.kind !== "not_found" && <Button label="Retry" variant="secondary" onPress={() => void faces.reload()} />}
            </>
          ) : !faces.data || !image.width || !image.height ? (
            <LoadingState label="Loading image..." />
          ) : (
            <>
              <FaceOverlay investigationId={investigationId} image={image} width={image.width} height={image.height} faces={faces.data} />
              <Text style={styles.body}>
                {count === 0 ? "No faces detected in this image." : `${count} face region${count === 1 ? "" : "s"} detected.`}
              </Text>
              {count > 0 && (
                <View style={local.table} accessibilityLabel="Detected faces">
                  <View style={local.row}>
                    <Text style={[local.cell, local.head, { flex: 0.6 }]}>Face</Text>
                    <Text style={[local.cell, local.head, { flex: 2 }]}>Box (x, y, w × h)</Text>
                    <Text style={[local.cell, local.head, { flex: 1 }]}>Quality</Text>
                  </View>
                  {faces.data.map((face) => (
                    <View
                      key={face.id}
                      style={local.row}
                      accessible
                      accessibilityLabel={`Face ${face.face_index}: box ${face.x}, ${face.y}, ${face.width} by ${face.height}; quality ${face.quality_score?.toFixed(2) ?? "unknown"}`}
                    >
                      <Text style={[local.cell, { flex: 0.6 }]}>{face.face_index}</Text>
                      <Text style={[local.cell, { flex: 2 }]}>
                        {face.x}, {face.y}, {face.width} × {face.height}
                      </Text>
                      <Text style={[local.cell, { flex: 1 }]}>{face.quality_score?.toFixed(2) ?? "—"}</Text>
                    </View>
                  ))}
                </View>
              )}
              <Text style={styles.muted}>
                A detected face is an image region, not an identification. Quality is a technical image-quality heuristic (size,
                sharpness, exposure), not a confidence that this is any particular person.
              </Text>
              <View style={{ gap: 4 }}>
                <Text style={styles.muted}>
                  {image.width} × {image.height} · Uploaded {formatDateTime(image.created_at)}
                </Text>
                {image.processed_at && <Text style={styles.muted}>Processed {formatDateTime(image.processed_at)}</Text>}
              </View>
            </>
          )}
        </ScrollView>
      </SafeAreaView>
    </Modal>
  );
}

interface FaceOverlayProps {
  investigationId: number;
  image: InvestigationImage;
  /** Original image size; face boxes are stored in these pixel coordinates. */
  width: number;
  height: number;
  faces: DetectedFace[];
}

/**
 * The image with its stored face boxes on top (the web's FaceOverlay): a container with the original aspect
 * ratio, the image stretched to fill it, and boxes as percentages of the original size, so they stay aligned at
 * any displayed size. No detection happens here; the boxes are the backend's records.
 */
export function FaceOverlay({ investigationId, image, width, height, faces }: FaceOverlayProps) {
  return (
    <View style={[local.overlay, { aspectRatio: width / height }]}>
      <ProtectedImage investigationId={investigationId} image={image} style={local.fill} resizeMode="stretch" />
      {faces.map((face) => (
        <View
          key={face.id}
          testID="face-box"
          accessibilityLabel={`Face ${face.face_index}`}
          style={[
            local.box,
            {
              left: `${(face.x / width) * 100}%`,
              top: `${(face.y / height) * 100}%`,
              width: `${(face.width / width) * 100}%`,
              height: `${(face.height / height) * 100}%`,
            },
          ]}
        >
          <Text style={local.boxLabel}>FACE {face.face_index}</Text>
        </View>
      ))}
    </View>
  );
}

const local = StyleSheet.create({
  fill: { position: "absolute", top: 0, left: 0, right: 0, bottom: 0 },
  header: { flexDirection: "row", alignItems: "center", gap: 12, paddingHorizontal: 20, paddingVertical: 14, borderBottomWidth: 1, borderBottomColor: colors.border },
  overlay: { width: "100%", borderRadius: 10, overflow: "hidden", borderWidth: 1, borderColor: colors.border, backgroundColor: colors.zinc950 },
  box: { position: "absolute", borderWidth: 2, borderColor: "#6ee7b7", borderRadius: 2 },
  boxLabel: { position: "absolute", top: 0, left: 0, backgroundColor: "#6ee7b7", color: "#09090b", fontSize: 9, fontWeight: "700", paddingHorizontal: 3, fontFamily: fonts.mono },
  table: { borderWidth: 1, borderColor: colors.border, borderRadius: 10 },
  row: { flexDirection: "row", borderBottomWidth: 1, borderBottomColor: colors.border },
  cell: { color: colors.text, fontSize: 13, fontFamily: fonts.mono, paddingHorizontal: 10, paddingVertical: 8 },
  head: { color: colors.textMuted, fontFamily: undefined, fontWeight: "600" },
});
