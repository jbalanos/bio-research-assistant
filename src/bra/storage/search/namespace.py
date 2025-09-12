"""Namespace management for OpenSearch indices.

This module handles namespace isolation and index naming conventions
following the ADR specification for unified hybrid indexing.
"""

from typing import List, Optional
import re
import uuid

from bra.models import NamespaceConfig, CollectionInfo, IndexManagementResult


class NamespaceManager:
    """Manages namespace isolation and index naming for collections."""
    
    def __init__(self, config: Optional[NamespaceConfig] = None):
        """Initialize namespace manager with configuration.
        
        Args:
            config: Namespace configuration, uses default if not provided
        """
        self.config = config or NamespaceConfig()
    
    def generate_index_name(self, collection_info: CollectionInfo) -> str:
        """Generate ADR-compliant index name for collection.
        
        Args:
            collection_info: Collection information for index naming
            
        Returns:
            Properly formatted index name following ADR conventions
            
        Examples:
            Public: "public.passages.v1"
            Private: "user:550e8400-e29b-41d4-a716-446655440000:my-collection.passages.v1"
        """
        if collection_info.is_public:
            # Public collection: "public.passages.v1"
            return f"{self.config.public_namespace}.{self.config.index_type}.{self.config.index_version}"
        else:
            # Private collection: "user:uuid:collection-id.passages.v1"
            if not collection_info.user_id:
                raise ValueError("Private collection requires user_id")
            
            return (f"{self.config.user_namespace_prefix}:"
                   f"{collection_info.user_id}:"
                   f"{collection_info.collection_id}."
                   f"{self.config.index_type}."
                   f"{self.config.index_version}")
    
    def parse_collection_from_index(self, index_name: str) -> Optional[CollectionInfo]:
        """Parse collection information from index name.
        
        Args:
            index_name: OpenSearch index name to parse
            
        Returns:
            CollectionInfo if parseable, None otherwise
        """
        try:
            # Check for public collection pattern: "public.passages.v1"
            public_pattern = f"{self.config.public_namespace}.{self.config.index_type}.{self.config.index_version}"
            if index_name == public_pattern:
                return CollectionInfo(
                    collection_id="public",
                    is_public=True
                )
            
            # Check for private collection pattern: "user:uuid:collection-id.passages.v1"
            private_pattern = f"{self.config.user_namespace_prefix}:"
            if index_name.startswith(private_pattern):
                # Remove prefix and suffix
                remaining = index_name[len(private_pattern):]
                suffix = f".{self.config.index_type}.{self.config.index_version}"
                
                if remaining.endswith(suffix):
                    # Extract user_id:collection_id part
                    user_collection_part = remaining[:-len(suffix)]
                    
                    # Split on first colon to separate user_id and collection_id
                    if ":" in user_collection_part:
                        user_id, collection_id = user_collection_part.split(":", 1)
                        
                        return CollectionInfo(
                            collection_id=collection_id,
                            user_id=user_id,
                            is_public=False
                        )
            
            return None
            
        except Exception:
            return None
    
    def validate_collection_id(self, collection_id: str) -> bool:
        """Validate collection ID format and characters.
        
        Args:
            collection_id: Collection identifier to validate
            
        Returns:
            True if valid collection ID format
        """
        if not collection_id or not isinstance(collection_id, str):
            return False
        
        # Allow alphanumeric, hyphens, underscores
        # Disallow spaces, colons (used in namespace), and special chars
        pattern = r'^[a-zA-Z0-9_-]+$'
        
        return bool(re.match(pattern, collection_id))
    
    def validate_user_id(self, user_id: str) -> bool:
        """Validate user UUID format.
        
        Args:
            user_id: User UUID to validate
            
        Returns:
            True if valid UUID format
        """
        if not user_id or not isinstance(user_id, str):
            return False
        
        # UUID4 format validation
        uuid_pattern = r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$'
        
        return bool(re.match(uuid_pattern, user_id.lower()))
    
    def get_searchable_indices(self, collection_ids: List[str], user_id: Optional[str] = None) -> List[str]:
        """Get list of searchable index names for given collections.
        
        Args:
            collection_ids: List of collection identifiers to search
            user_id: User UUID for private collection access
            
        Returns:
            List of index names that user can search
        """
        searchable_indices = []
        
        for collection_id in collection_ids:
            if self.is_public_collection(collection_id):
                # Public collection - always searchable
                collection_info = CollectionInfo(
                    collection_id=collection_id,
                    is_public=True
                )
                index_name = self.generate_index_name(collection_info)
                searchable_indices.append(index_name)
                
            else:
                # Private collection - only if user has access
                if user_id and self.validate_user_id(user_id):
                    collection_info = CollectionInfo(
                        collection_id=collection_id,
                        user_id=user_id,
                        is_public=False
                    )
                    index_name = self.generate_index_name(collection_info)
                    searchable_indices.append(index_name)
                # If no user_id or invalid user_id, skip private collection
        
        return searchable_indices
    
    def is_public_collection(self, collection_id: str) -> bool:
        """Check if collection ID refers to public collection.
        
        Args:
            collection_id: Collection identifier to check
            
        Returns:
            True if public collection, False if private
        """
        return collection_id == self.config.public_namespace


class IndexLifecycleManager:
    """Manages index lifecycle operations for namespace isolation."""
    
    def __init__(self, namespace_manager: NamespaceManager):
        """Initialize with namespace manager dependency.
        
        Args:
            namespace_manager: Namespace manager for index naming
        """
        self.namespace_manager = namespace_manager
    
    async def ensure_collection_index_exists(self, collection_info: CollectionInfo, mapping: dict) -> IndexManagementResult:
        """Ensure index exists for collection with proper mapping.
        
        Args:
            collection_info: Collection requiring index
            mapping: OpenSearch mapping configuration
            
        Returns:
            Result of index creation/verification operation
        """
        # Generate index name using namespace manager
        index_name = self.namespace_manager.generate_index_name(collection_info)
        
        try:
            # For now, return success - actual OpenSearch integration would check/create
            # This will be wired to the OpenSearch client in the indexer
            return IndexManagementResult(
                operation="create",
                index_name=index_name,
                success=True,
                details={"mapping_provided": bool(mapping)},
                error_message=None
            )
        except Exception as e:
            return IndexManagementResult(
                operation="create",
                index_name=index_name,
                success=False,
                details={},
                error_message=str(e)
            )
    
    async def delete_collection_index(self, collection_info: CollectionInfo) -> IndexManagementResult:
        """Delete index for a collection.
        
        Args:
            collection_info: Collection whose index should be deleted
            
        Returns:
            Result of index deletion operation
        """
        # Generate index name using namespace manager
        index_name = self.namespace_manager.generate_index_name(collection_info)
        
        try:
            # For now, return success - actual OpenSearch integration would delete
            # This will be wired to the OpenSearch client in the indexer
            return IndexManagementResult(
                operation="delete",
                index_name=index_name,
                success=True,
                details={},
                error_message=None
            )
        except Exception as e:
            return IndexManagementResult(
                operation="delete",
                index_name=index_name,
                success=False,
                details={},
                error_message=str(e)
            )
    
    async def list_user_collection_indices(self, user_id: str) -> List[str]:
        """List all index names for a user's collections.
        
        Args:
            user_id: User UUID to find collections for
            
        Returns:
            List of index names belonging to the user
        """
        # For now, return empty list - actual implementation would query OpenSearch
        # This would list all indices matching the user namespace pattern
        if not self.namespace_manager.validate_user_id(user_id):
            return []
        
        # Pattern would be: "user:{user_id}:*.passages.v1"
        # This will be implemented when we have real OpenSearch client integration
        return []