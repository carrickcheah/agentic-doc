export interface S3File {
  key: string;
  filename: string;
  size: number;
  lastModified: string;
  contentType: string;
  etag: string;
}

export interface UploadResponse {
  message: string;
  key: string;
  url: string;
}

export interface DeleteResponse {
  message: string;
}

export interface FileMetadata {
  key: string;
  size: number;
  last_modified: string;
  content_type?: string;
  metadata?: Record<string, string>;
}

export interface ListFilesParams {
  prefix?: string;
  sort_by?: 'name' | 'size' | 'date';
  order?: 'asc' | 'desc';
}
