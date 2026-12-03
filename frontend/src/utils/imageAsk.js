/** 答疑贴图：压缩成 JPEG data URL，控制体积后再发给后端。 */

const ALLOWED = new Set(["image/jpeg", "image/png", "image/webp", "image/gif"]);

export function isAskImageFile(file) {
  if (!file || !file.type) return false;
  return ALLOWED.has(file.type) || /\.(jpe?g|png|webp|gif)$/i.test(file.name || "");
}

/**
 * @param {File|Blob} file
 * @param {{ maxEdge?: number, quality?: number }} [opts]
 * @returns {Promise<{ dataUrl: string, mime: string, width: number, height: number }>}
 */
export function fileToAskImage(file, { maxEdge = 1280, quality = 0.82 } = {}) {
  return new Promise((resolve, reject) => {
    if (!file) {
      reject(new Error("没有选择图片"));
      return;
    }
    if (file.size > 12 * 1024 * 1024) {
      reject(new Error("图片太大，请选 12MB 以内的截图"));
      return;
    }
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      const w0 = img.naturalWidth || img.width;
      const h0 = img.naturalHeight || img.height;
      if (!w0 || !h0) {
        reject(new Error("无法读取图片尺寸"));
        return;
      }
      const scale = Math.min(1, maxEdge / Math.max(w0, h0));
      const w = Math.max(1, Math.round(w0 * scale));
      const h = Math.max(1, Math.round(h0 * scale));
      const canvas = document.createElement("canvas");
      canvas.width = w;
      canvas.height = h;
      const ctx = canvas.getContext("2d");
      if (!ctx) {
        reject(new Error("浏览器不支持图片压缩"));
        return;
      }
      ctx.drawImage(img, 0, 0, w, h);
      let dataUrl = "";
      try {
        dataUrl = canvas.toDataURL("image/jpeg", quality);
      } catch (e) {
        reject(e instanceof Error ? e : new Error("图片压缩失败"));
        return;
      }
      if (!dataUrl || dataUrl.length > 6_500_000) {
        reject(new Error("压缩后仍过大，请换一张更清晰的局部截图"));
        return;
      }
      resolve({ dataUrl, mime: "image/jpeg", width: w, height: h });
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error("图片加载失败，请换一张再试"));
    };
    img.src = url;
  });
}

/** 会话持久化：丢掉超大 data URL，只留标记，避免撑爆 localStorage */
export function sanitizeMessagesForPersist(messages) {
  return (messages || []).map((m) => {
    if (!m || typeof m !== "object") return m;
    const img = String(m.image || "");
    if (!img) return m;
    if (img.length <= 90_000) return m;
    return { ...m, image: "", hadImage: true };
  });
}
