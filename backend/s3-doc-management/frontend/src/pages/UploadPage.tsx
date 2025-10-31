import { FileUploadZone } from '../components/FileUploadZone';

export const UploadPage = () => {
  return (
    <div className="min-h-screen bg-gray-50 py-8">
      <div className="max-w-4xl mx-auto px-4">
        <h1 className="text-3xl font-bold text-gray-900 mb-2">Upload Files</h1>
        <p className="text-gray-600 mb-8">
          Upload files to S3 storage. Drag and drop or click to browse.
        </p>

        <FileUploadZone />
      </div>
    </div>
  );
};
