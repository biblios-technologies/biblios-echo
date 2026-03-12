
# chunking.py

def chunk_transcript_with_timestamps(segments: list, chunk_size: int = 300, overlap: int = 50) -> list:
    chunks = []
    current_chunk = []
    current_word_count = 0
    
    for segment in segments:
        words = segment['text'].split()
        
        if current_word_count + len(words) > chunk_size and current_chunk:
            chunk_text = ' '.join([s['text'] for s in current_chunk])
            chunks.append({
                'text': chunk_text,
                'start_time': current_chunk[0]["start"],
                'end_time': current_chunk[-1]["end"]
            })
            
            overlap_segments = current_chunk[-2:] if len(current_chunk) > 2 else current_chunk
            current_chunk = overlap_segments
            current_word_count = sum(len(s['text'].split()) for s in overlap_segments)
        
        current_chunk.append(segment)
        current_word_count += len(words)
    
    if current_chunk:
        chunk_text = ' '.join([s['text'] for s in current_chunk])
        chunks.append({
            'text': chunk_text,
            'start_time': current_chunk[0]["start"],
            'end_time': current_chunk[-1]["end"]
        })
    
    return chunks