"""S3 Document Management Service.

Provides S3 operations using boto3 for real AWS S3 integration.
"""

import os
import logging
from datetime import datetime
from typing import List, Optional, BinaryIO
from pathlib import Path

import boto3
from botocore.exceptions import ClientError, NoCredentialsError
from botocore.config import Config

logger = logging.getLogger(__name__)


class S3Service:
    """Service for S3 document operations."""

    def __init__(
        self,
        bucket_name: str,
        aws_access_key_id: Optional[str] = None,
        aws_secret_access_key: Optional[str] = None,
        region_name: str = "ap-southeast-2"
    ):
        """
        Initialize S3 service.

        Args:
            bucket_name: Name of the S3 bucket
            aws_access_key_id: AWS access key (optional, uses env if not provided)
            aws_secret_access_key: AWS secret key (optional, uses env if not provided)
            region_name: AWS region name
        """
        self.bucket_name = bucket_name
        self.region_name = region_name

        # Configure boto3 client
        config = Config(
            region_name=region_name,
            signature_version='s3v4',
            retries={'max_attempts': 3, 'mode': 'standard'}
        )

        try:
            self.s3_client = boto3.client(
                's3',
                aws_access_key_id=aws_access_key_id,
                aws_secret_access_key=aws_secret_access_key,
                region_name=region_name,
                config=config
            )
            logger.info(f"S3 client initialized for bucket: {bucket_name}")
        except NoCredentialsError:
            logger.error("AWS credentials not found")
            raise

    def list_files(
        self,
        prefix: str = "",
        max_keys: int = 1000
    ) -> List[dict]:
        """
        List files in S3 bucket.

        Args:
            prefix: Filter by key prefix (folder path)
            max_keys: Maximum number of files to return

        Returns:
            List of file metadata dictionaries
        """
        try:
            response = self.s3_client.list_objects_v2(
                Bucket=self.bucket_name,
                Prefix=prefix,
                MaxKeys=max_keys
            )

            if 'Contents' not in response:
                return []

            files = []
            for obj in response['Contents']:
                # Skip directory markers
                if obj['Key'].endswith('/'):
                    continue

                # Get content type
                try:
                    head_response = self.s3_client.head_object(
                        Bucket=self.bucket_name,
                        Key=obj['Key']
                    )
                    content_type = head_response.get('ContentType', 'application/octet-stream')
                except ClientError:
                    content_type = 'application/octet-stream'

                files.append({
                    'key': obj['Key'],
                    'filename': Path(obj['Key']).name,
                    'size': obj['Size'],
                    'lastModified': obj['LastModified'].isoformat(),
                    'contentType': content_type,
                    'etag': obj['ETag'].strip('"')
                })

            logger.info(f"Listed {len(files)} files from bucket: {self.bucket_name}")
            return files

        except ClientError as e:
            logger.error(f"Error listing files: {e}")
            raise

    def upload_file(
        self,
        file_obj: BinaryIO,
        key: str,
        content_type: str = 'application/octet-stream',
        metadata: Optional[dict] = None
    ) -> dict:
        """
        Upload file to S3.

        Args:
            file_obj: File object to upload
            key: S3 object key (path)
            content_type: MIME type of the file
            metadata: Optional metadata dictionary

        Returns:
            Uploaded file metadata
        """
        try:
            extra_args = {
                'ContentType': content_type
            }

            if metadata:
                extra_args['Metadata'] = metadata

            self.s3_client.upload_fileobj(
                file_obj,
                self.bucket_name,
                key,
                ExtraArgs=extra_args
            )

            # Get file metadata
            response = self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=key
            )

            file_metadata = {
                'key': key,
                'filename': Path(key).name,
                'size': response['ContentLength'],
                'lastModified': response['LastModified'].isoformat(),
                'contentType': response['ContentType'],
                'etag': response['ETag'].strip('"')
            }

            logger.info(f"Uploaded file: {key}")
            return file_metadata

        except ClientError as e:
            logger.error(f"Error uploading file {key}: {e}")
            raise

    def download_file(self, key: str) -> bytes:
        """
        Download file from S3.

        Args:
            key: S3 object key

        Returns:
            File content as bytes
        """
        try:
            response = self.s3_client.get_object(
                Bucket=self.bucket_name,
                Key=key
            )

            content = response['Body'].read()
            logger.info(f"Downloaded file: {key} ({len(content)} bytes)")
            return content

        except ClientError as e:
            logger.error(f"Error downloading file {key}: {e}")
            raise

    def delete_file(self, key: str) -> None:
        """
        Delete file from S3.

        Args:
            key: S3 object key
        """
        try:
            self.s3_client.delete_object(
                Bucket=self.bucket_name,
                Key=key
            )
            logger.info(f"Deleted file: {key}")

        except ClientError as e:
            logger.error(f"Error deleting file {key}: {e}")
            raise

    def get_presigned_url(
        self,
        key: str,
        expires_in: int = 3600,
        http_method: str = 'GET'
    ) -> str:
        """
        Generate presigned URL for file access.

        Args:
            key: S3 object key
            expires_in: URL expiration in seconds
            http_method: HTTP method (GET or PUT)

        Returns:
            Presigned URL string
        """
        try:
            client_method = 'get_object' if http_method == 'GET' else 'put_object'

            url = self.s3_client.generate_presigned_url(
                client_method,
                Params={'Bucket': self.bucket_name, 'Key': key},
                ExpiresIn=expires_in
            )

            logger.info(f"Generated presigned URL for: {key}")
            return url

        except ClientError as e:
            logger.error(f"Error generating presigned URL for {key}: {e}")
            raise

    def file_exists(self, key: str) -> bool:
        """
        Check if file exists in S3.

        Args:
            key: S3 object key

        Returns:
            True if file exists, False otherwise
        """
        try:
            self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=key
            )
            return True

        except ClientError as e:
            if e.response['Error']['Code'] == '404':
                return False
            raise

    def get_file_metadata(self, key: str) -> dict:
        """
        Get file metadata from S3.

        Args:
            key: S3 object key

        Returns:
            File metadata dictionary
        """
        try:
            response = self.s3_client.head_object(
                Bucket=self.bucket_name,
                Key=key
            )

            return {
                'key': key,
                'filename': Path(key).name,
                'size': response['ContentLength'],
                'lastModified': response['LastModified'].isoformat(),
                'contentType': response['ContentType'],
                'etag': response['ETag'].strip('"'),
                'metadata': response.get('Metadata', {})
            }

        except ClientError as e:
            logger.error(f"Error getting metadata for {key}: {e}")
            raise

    def copy_file(
        self,
        source_key: str,
        destination_key: str,
        source_bucket: Optional[str] = None
    ) -> dict:
        """
        Copy file within S3.

        Args:
            source_key: Source object key
            destination_key: Destination object key
            source_bucket: Source bucket (defaults to same bucket)

        Returns:
            Destination file metadata
        """
        try:
            copy_source = {
                'Bucket': source_bucket or self.bucket_name,
                'Key': source_key
            }

            self.s3_client.copy_object(
                CopySource=copy_source,
                Bucket=self.bucket_name,
                Key=destination_key
            )

            logger.info(f"Copied file: {source_key} -> {destination_key}")
            return self.get_file_metadata(destination_key)

        except ClientError as e:
            logger.error(f"Error copying file {source_key}: {e}")
            raise
