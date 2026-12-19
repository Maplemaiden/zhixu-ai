<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from "vue";
import { api } from "../api";

const props = defineProps({
  noteId: { type: String, required: true },
  alt: { type: String, default: "课件截图" },
});

const src = ref("");
let objectUrl = "";

function revoke() {
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = "";
  src.value = "";
}

async function load() {
  revoke();
  if (!props.noteId) return;
  try {
    objectUrl = await api.fetchNoteImageUrl(props.noteId);
    src.value = objectUrl;
  } catch {
    src.value = "";
  }
}

watch(() => props.noteId, load);
onMounted(load);
onBeforeUnmount(revoke);
</script>

<template>
  <img v-if="src" class="note-snap" :src="src" :alt="alt" />
</template>

<style scoped>
.note-snap {
  display: block;
  width: min(100%, 420px);
  aspect-ratio: 16 / 9;
  object-fit: cover;
  border-radius: var(--radius);
  margin: 8px 0 0;
  background: #0b1724;
}
</style>
