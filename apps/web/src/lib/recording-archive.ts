/** Checkpoint MediaRecorder chunks locally so a refresh can recover saved audio. */
const DATABASE = "meeting-recording-recovery";
const STORE = "chunks";

export function recordingHeartbeat(
  meetingId: string,
  owner: string,
  active: boolean,
): void {
  try {
    const key = `meeting-recording-active:${meetingId}`;
    if (active)
      localStorage.setItem(key, JSON.stringify({ owner, at: Date.now() }));
    else if (JSON.parse(localStorage.getItem(key) || "null")?.owner === owner)
      localStorage.removeItem(key);
  } catch {
    /* In-memory recording remains available when storage is blocked. */
  }
}

export function hasActiveRecording(meetingId: string): boolean {
  try {
    const value = JSON.parse(
      localStorage.getItem(`meeting-recording-active:${meetingId}`) || "null",
    );
    return !!value && Date.now() - Number(value.at) < 5000;
  } catch {
    return false;
  }
}

function openArchive(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DATABASE, 1);
    request.onupgradeneeded = () =>
      request.result.createObjectStore(STORE, {
        keyPath: ["meetingId", "index"],
      });
    request.onsuccess = () => resolve(request.result);
    request.onerror = () =>
      reject(new Error("Không mở được bộ nhớ khôi phục bản thu."));
  });
}

export async function archiveRecordingChunk(
  meetingId: string,
  index: number,
  blob: Blob,
): Promise<void> {
  const db = await openArchive();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).put({ meetingId, index, blob });
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}

export async function recoverRecording(
  meetingId: string,
): Promise<File | undefined> {
  const db = await openArchive();
  try {
    const rows = await new Promise<Array<{ index: number; blob: Blob }>>(
      (resolve, reject) => {
        const tx = db.transaction(STORE, "readonly");
        const request = tx
          .objectStore(STORE)
          .getAll(
            IDBKeyRange.bound(
              [meetingId, 0],
              [meetingId, Number.MAX_SAFE_INTEGER],
            ),
          );
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      },
    );
    if (!rows.length || rows.some((row, i) => row.index !== i))
      return undefined;
    const type = rows[0].blob.type || "audio/webm";
    return new File(
      rows.map((row) => row.blob),
      `recovered-recording.${type.includes("ogg") ? "ogg" : "webm"}`,
      { type },
    );
  } finally {
    db.close();
  }
}

export async function clearRecordingArchive(meetingId: string): Promise<void> {
  const db = await openArchive();
  try {
    await new Promise<void>((resolve, reject) => {
      const tx = db.transaction(STORE, "readwrite");
      tx.objectStore(STORE).delete(
        IDBKeyRange.bound([meetingId, 0], [meetingId, Number.MAX_SAFE_INTEGER]),
      );
      tx.oncomplete = () => resolve();
      tx.onerror = () => reject(tx.error);
      tx.onabort = () => reject(tx.error);
    });
  } finally {
    db.close();
  }
}
