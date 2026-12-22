import { Images } from "lucide-react-native";
import { useCallback, useState } from "react";
import { FlatList, Text, View } from "react-native";
import { SafeAreaView } from "react-native-safe-area-context";

import { ImageCard } from "../../../../components/images/ImageCard";
import { ImageUpload } from "../../../../components/images/ImageUpload";
import { ImageViewer } from "../../../../components/images/ImageViewer";
import { clearSavedMatches, imagesKey, ProfileMatching } from "../../../../components/images/ProfileMatching";
import { Button, ConfirmSheet, ErrorBox, LoadingState, styles } from "../../../../components/ui";
import { useWorkspace } from "../../../../context/workspaceContext";
import { useApiResource } from "../../../../hooks/useApiResource";
import { imagesApi } from "../../../../services/images";
import type { InvestigationImage } from "../../../../types/image";
import { isClosed } from "../../../../types/investigation";
import { errorText } from "../../../../utils/errors";
import { colors } from "../../../../utils/theme";

/**
 * "Images & Faces" (the web's ImagesPanel): upload, the investigation's images with their processing state and
 * face counts, a full-screen viewer with the stored face boxes, and delete. Upload is synchronous (validation and
 * face detection finish before the response), so there is no polling: the list reloads after each change.
 */
export default function ImagesScreen() {
  const { investigation, refresh } = useWorkspace();
  const id = investigation.id;
  const images = useApiResource(() => imagesApi.list(id), [id]);
  const [refreshing, setRefreshing] = useState(false);
  const [viewing, setViewing] = useState<InvestigationImage | null>(null);
  const [toDelete, setToDelete] = useState<InvestigationImage | null>(null);
  const [deleting, setDeleting] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  // Bumped on every deletion: re-mounts the upload box so its "Uploaded …" message doesn't outlive the image.
  const [uploadVersion, setUploadVersion] = useState(0);

  const closed = isClosed(investigation.status);
  const { reload: reloadImages } = images;
  // Uploads and deletions change the investigation too (updated_at): reload both (and later phases' data).
  const refreshAll = useCallback(() => Promise.all([reloadImages(), refresh()]), [reloadImages, refresh]);
  const view = useCallback((image: InvestigationImage) => setViewing(image), []);
  const askDelete = useCallback((image: InvestigationImage) => {
    setDeleteError(null);
    setToDelete(image);
  }, []);

  async function pullToRefresh() {
    setRefreshing(true);
    await refreshAll();
    setRefreshing(false);
  }

  async function confirmDelete() {
    if (!toDelete) return;
    setDeleting(true);
    setDeleteError(null);
    try {
      await imagesApi.remove(id, toDelete.id); // the backend removes its faces and their results too
      clearSavedMatches(id); // match results belong to one exact set of images
      setToDelete(null);
      setUploadVersion((version) => version + 1);
      await refreshAll();
    } catch (err) {
      setDeleteError(errorText(err));
    } finally {
      setDeleting(false);
    }
  }

  const header = (
    <View style={{ gap: 14, marginBottom: 14 }}>
      <View style={[styles.card, { gap: 12 }]}>
        <View style={{ flexDirection: "row", alignItems: "center", gap: 6 }}>
          <Images color={colors.textMuted} size={14} />
          <Text style={{ color: colors.text, fontSize: 14, fontWeight: "600" }} accessibilityRole="header">
            Images
          </Text>
        </View>
        <ImageUpload
          key={uploadVersion}
          investigationId={id}
          disabledReason={closed ? `This investigation is ${investigation.status.toLowerCase()}; set it to ACTIVE to add images.` : null}
          onUploaded={() => {
            clearSavedMatches(id);
            return refreshAll();
          }}
        />
      </View>
      {images.loading && !images.data ? (
        <LoadingState label="Loading images..." />
      ) : images.error ? (
        <>
          <ErrorBox title="Could not load images" message={images.error.message} />
          <Button label="Retry" variant="secondary" onPress={() => void images.reload()} />
        </>
      ) : null}
    </View>
  );

  return (
    <SafeAreaView style={styles.screen} edges={["bottom"]}>
      <FlatList
        data={images.data?.items ?? []}
        keyExtractor={(image) => String(image.id)}
        renderItem={({ item }) => <ImageCard investigationId={id} image={item} onView={view} onDelete={askDelete} />}
        ItemSeparatorComponent={Separator}
        ListHeaderComponent={header}
        ListEmptyComponent={
          images.data ? (
            <View style={{ alignItems: "center", gap: 6, paddingVertical: 24 }}>
              <Images color={colors.textFaint} size={24} />
              <Text style={styles.body}>No images uploaded yet.</Text>
              <Text style={[styles.muted, { textAlign: "center" }]}>Upload an authorized image to begin visual analysis.</Text>
            </View>
          ) : null
        }
        ListFooterComponent={
          images.data && images.data.items.length > 0 ? (
            <View style={{ gap: 14, marginTop: 14 }}>
              {images.data.total > images.data.items.length && (
                <Text style={styles.muted}>
                  Showing {images.data.items.length} of {images.data.total} images.
                </Text>
              )}
              {/* Keyed by the image set: a different set starts without (stale) results. */}
              <ProfileMatching key={imagesKey(images.data.items)} investigationId={id} imagesKey={imagesKey(images.data.items)} />
            </View>
          ) : null
        }
        contentContainerStyle={{ padding: 20 }}
        initialNumToRender={4}
        windowSize={5}
        refreshing={refreshing}
        onRefresh={() => void pullToRefresh()}
      />
      {viewing && <ImageViewer investigationId={id} image={viewing} onClose={() => setViewing(null)} />}
      <ConfirmSheet
        visible={toDelete !== null}
        title="Delete image?"
        confirmLabel="Delete image"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setToDelete(null)}
        message={
          <>
            <Text style={{ color: colors.text, fontWeight: "600" }}>{toDelete?.file_name}</Text>, its detected faces and their similarity
            results will be permanently deleted. This cannot be undone.
          </>
        }
      />
    </SafeAreaView>
  );
}

function Separator() {
  return <View style={{ height: 12 }} />;
}
