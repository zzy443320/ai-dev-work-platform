import { computed, ref } from 'vue'
import { api } from '../api/client.js'
import { useArtifacts } from './useArtifacts.js'

export function useTaskOutput(kind, runTask) {
  const { openArtifact } = useArtifacts()
  const artifact = ref(null)
  const artifactId = ref('')
  const loading = ref(false)
  const error = ref('')
  const files = computed(() => artifact.value?.files || [])
  const checklist = computed(() => artifact.value?.checklist || [])

  async function generate() {
    if (loading.value) return false
    loading.value = true
    error.value = ''
    try {
      const result = await runTask(kind)
      if (!result) return false
      if (!result.artifact?.id) {
        error.value = result.error || '本轮未生成产出物。'
        return false
      }
      artifactId.value = result.artifact.id
      artifact.value = null
      artifact.value = await api.artifact(artifactId.value)
      error.value = artifact.value.error || ''
      return true
    } catch (problem) {
      error.value = `加载产出物失败：${problem.message || problem}`
      return !!artifactId.value
    } finally {
      loading.value = false
    }
  }

  function review() {
    if (artifactId.value) openArtifact(artifactId.value)
  }

  return { artifact, artifactId, files, checklist, error, loading, generate, review }
}
