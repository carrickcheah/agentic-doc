import axios from 'axios';
import type { S3File, UploadResponse, DeleteResponse, FileMetadata, ListFilesParams } from '../types/s3';

const API_BASE_URL = 'http://localhost:8001';

const api = axios.create({
  baseURL: API_BASE_URL,
  headers: {
    'Content-Type': 'application/json',
  },
});

export const s3Api = {
  async listFiles(params?: ListFilesParams): Promise<S3File[]> {
    const response = await api.get<{ files: S3File[]; count: number }>('/api/s3/files', { params });
    return response.data.files;
  },

  async uploadFile(file: File): Promise<UploadResponse> {
    const formData = new FormData();
    formData.append('file', file);

    const response = await api.post<UploadResponse>('/api/s3/upload', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return response.data;
  },

  async deleteFile(key: string): Promise<DeleteResponse> {
    const response = await api.delete<DeleteResponse>(`/api/s3/delete/${encodeURIComponent(key)}`);
    return response.data;
  },

  async downloadFile(key: string): Promise<Blob> {
    const response = await api.get(`/api/s3/download/${encodeURIComponent(key)}`, {
      responseType: 'blob',
    });
    return response.data;
  },

  async getPresignedUrl(key: string): Promise<string> {
    const response = await api.get<{ url: string }>(`/api/s3/presigned/${encodeURIComponent(key)}`);
    return response.data.url;
  },

  async getFileMetadata(key: string): Promise<FileMetadata> {
    const response = await api.get<FileMetadata>(`/api/s3/metadata/${encodeURIComponent(key)}`);
    return response.data;
  },
};
