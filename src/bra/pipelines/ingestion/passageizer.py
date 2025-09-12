"""Text passageization for Bio Research Assistant ingestion pipeline.

This module handles chunking documents into overlapping passages for indexing and retrieval.
"""

from typing import List, Dict, Any
import re

from bra.models import CorpusDoc, Passage


class Passageizer:
    """Converts documents into overlapping passages for search indexing."""
    
    def __init__(self, passage_length: int = 1400, overlap: int = 200):
        """Initialize passageizer.
        
        Args:
            passage_length: Target passage length in characters
            overlap: Character overlap between passages
        """
        self.passage_length = passage_length
        self.overlap = overlap
        self.version = "0.1.0"
    
    async def create_passages(self, doc: CorpusDoc) -> List[Passage]:
        """Convert a document into overlapping passages.
        
        Args:
            doc: Document to passageize
            
        Returns:
            List[Passage]: Passages with character offsets
        """
        passages = []
        
        # Process each section separately
        for section in doc.sections:
            section_passages = self._create_section_passages(
                doc.doc_id, section, doc.collection_id
            )
            passages.extend(section_passages)
        
        return passages
    
    def _create_section_passages(self, doc_id: str, section: Dict[str, str], 
                               collection_id: str) -> List[Passage]:
        """Create passages from a single document section.
        
        Args:
            doc_id: Document identifier
            section: Section dictionary with name and text
            collection_id: Collection identifier
            
        Returns:
            List of passages from this section
        """
        passages = []
        text = section["text"]
        section_name = section["name"]
        
        if len(text) <= self.passage_length:
            # Short section - create single passage
            passage_id = f"{doc_id}#{section_name}#0-{len(text)}"
            passages.append(Passage(
                passage_id=passage_id,
                doc_id=doc_id,
                section=section_name,
                text=text,
                char_start=0,
                char_end=len(text),
                rank_scores={},
                from_collection=collection_id
            ))
        else:
            # Long section - create overlapping passages
            passages.extend(self._create_overlapping_passages(
                doc_id, section_name, text, collection_id
            ))
        
        return passages
    
    def _create_overlapping_passages(self, doc_id: str, section_name: str, 
                                   text: str, collection_id: str) -> List[Passage]:
        """Create overlapping passages from long text.
        
        Args:
            doc_id: Document identifier
            section_name: Section name
            text: Text to chunk
            collection_id: Collection identifier
            
        Returns:
            List of overlapping passages
        """
        passages = []
        start = 0
        passage_num = 0
        
        while start < len(text):
            # Determine end position
            end = min(start + self.passage_length, len(text))
            
            # Try to break at sentence boundary if not at the end
            if end < len(text):
                adjusted_end = self._find_sentence_boundary(text, end, start)
                if adjusted_end > start:
                    end = adjusted_end
            
            # Extract passage text
            passage_text = text[start:end].strip()
            
            if passage_text:  # Only create non-empty passages
                passage_id = f"{doc_id}#{section_name}#{start}-{end}"
                passages.append(Passage(
                    passage_id=passage_id,
                    doc_id=doc_id,
                    section=section_name,
                    text=passage_text,
                    char_start=start,
                    char_end=end,
                    rank_scores={},
                    from_collection=collection_id
                ))
            
            # Move to next passage start position
            if end >= len(text):
                break
            
            # Calculate next start with overlap
            next_start = end - self.overlap
            if next_start <= start:
                # Avoid infinite loop - move forward at least a bit
                next_start = start + max(1, self.passage_length // 2)
            
            start = next_start
            passage_num += 1
        
        return passages
    
    def _find_sentence_boundary(self, text: str, preferred_end: int, min_start: int) -> int:
        """Find a good sentence boundary near the preferred end position.
        
        Args:
            text: Full text
            preferred_end: Preferred end position
            min_start: Minimum start position (don't go before this)
            
        Returns:
            Adjusted end position at sentence boundary
        """
        # Sentence ending punctuation
        sentence_endings = ['.', '!', '?', ';']
        
        # Search window around preferred end
        search_start = max(min_start, preferred_end - 200)
        search_end = min(len(text), preferred_end + 100)
        
        # Find sentence endings in the search window
        best_pos = preferred_end
        for i in range(preferred_end, search_start - 1, -1):
            if i < len(text) and text[i] in sentence_endings:
                # Check if this looks like end of sentence (not abbreviation)
                if self._is_sentence_end(text, i):
                    best_pos = i + 1
                    break
        
        # If no good break point found, try forward search
        if best_pos == preferred_end:
            for i in range(preferred_end, search_end):
                if i < len(text) and text[i] in sentence_endings:
                    if self._is_sentence_end(text, i):
                        best_pos = i + 1
                        break
        
        return best_pos
    
    def _is_sentence_end(self, text: str, pos: int) -> bool:
        """Check if a punctuation mark is likely the end of a sentence.
        
        Args:
            text: Full text
            pos: Position of punctuation mark
            
        Returns:
            True if likely sentence end
        """
        if pos >= len(text) - 1:
            return True
        
        char = text[pos]
        next_char = text[pos + 1] if pos + 1 < len(text) else ' '
        
        # Period followed by space and capital letter
        if char == '.' and next_char.isspace():
            # Look ahead for capital letter
            for i in range(pos + 1, min(len(text), pos + 5)):
                if text[i].isalpha():
                    return text[i].isupper()
            return True
        
        # Question mark or exclamation point
        if char in ['?', '!']:
            return next_char.isspace() or next_char in ['\n', '\r']
        
        # Semicolon (less reliable but can indicate sentence boundary)
        if char == ';':
            return next_char.isspace()
        
        return False
    
    async def create_passages_batch(self, docs: List[CorpusDoc]) -> List[List[Passage]]:
        """Create passages for multiple documents.
        
        Args:
            docs: List of documents to process
            
        Returns:
            List of passage lists (one per document)
        """
        results = []
        for doc in docs:
            passages = await self.create_passages(doc)
            results.append(passages)
        return results