import axios from 'axios'

const api = axios.create({
  baseURL: '/api/backend',
  timeout: 30000,
})

export const getHealth = async () =>
  (await api.get('/health')).data

export const getJobs = async (limit = 50) =>
  (await api.get('/jobs', { params: { limit } })).data

export const getJob = async (id) =>
  (await api.get(`/jobs/${id}`)).data

export const approveReviewJob = async (id, script) =>
  (await api.post(`/jobs/${id}/review/approve`, { script }, {
    timeout: 600000,
  })).data

export const getPodcasts = async () =>
  (await api.get('/podcasts')).data

export const getPodcast = async (id) =>
  (await api.get(`/podcasts/${id}`)).data

export const deletePodcast = async (id) =>
  (await api.delete(`/podcasts/${id}`)).data

export const createPodcast = async (file, prompt, duration, voiceMode = 'dual') => {
  const form = new FormData()
  form.append('file', file)
  form.append('user_prompt', prompt)
  form.append('duration', String(duration))
  form.append('voice_mode', voiceMode)

  return (await axios.post(
    '/api/n8n/webhook/podcast-generate',
    form,
    { timeout: 60000 }
  )).data
}

export const getAudioUrl = (id) =>
  `/api/backend/audio/${id}`

export default api

export const generateVideo = async (id) =>
  (await api.post(`/video/${id}/generate`, null, {
    timeout: 600000
  })).data

export const getVideoUrl = (id) =>
  `/api/backend/video/${id}`

export const generateAnimatedVideo = async (id, options = {}) => {
    const response = await api.post(
        `/animated-video/${id}/generate`,
        null,
        { params: options }
    );
    return response.data;
};

export const getVideoJob = async (jobId) => {
    const response = await api.get(
        `/video-jobs/${jobId}`
    );
    return response.data;
};

export const getAnimatedVideoUrl = (id) =>
    `/api/backend/animated-video/${id}`;

