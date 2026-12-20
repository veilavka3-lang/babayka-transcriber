#!/usr/bin/env python3
"""Local transcription (optional faster-whisper) or export of supplied timed segments."""
import argparse
import json
import math
from pathlib import Path

def stamp(seconds, sep=','):
    ms = round(seconds * 1000)
    hours, ms = divmod(ms, 3600000)
    minutes, ms = divmod(ms, 60000)
    secs, ms = divmod(ms, 1000)
    return f'{hours:02}:{minutes:02}:{secs:02}{sep}{ms:03}'

def validate(data):
    if not isinstance(data, list):
        raise ValueError('Expected JSON array of segment objects')
    result = []
    last = 0.0
    for i, s in enumerate(data, 1):
        if not isinstance(s, dict):
            raise ValueError(f'Segment {i}: expected object')
        start, end, speech = s['start'], s['end'], s['text']
        if isinstance(start, bool) or isinstance(end, bool) or not isinstance(start, (int, float)) or not isinstance(end, (int, float)):
            raise ValueError(f'Segment {i}: timestamps must be numbers')
        if not math.isfinite(start) or not math.isfinite(end) or start < last or end <= start or round(end*1000) <= round(start*1000):
            raise ValueError(f'Segment {i}: invalid, overlapping or out-of-order timing')
        if not isinstance(speech, str) or not speech.strip():
            raise ValueError(f'Segment {i}: missing text')
        result.append({'start': start, 'end': end, 'text': speech.strip()})
        last = end
    return result

def export(segments, destination, language, method):
    segments = validate(segments)
    destination.mkdir(parents=True, exist_ok=False)
    txt = '\n'.join(f"[{stamp(s['start'], '.')}] {s['text']}" for s in segments)
    srt = '\n\n'.join(f"{i}\n{stamp(s['start'])} --> {stamp(s['end'])}\n{s['text']}" for i, s in enumerate(segments, 1))
    (destination/'transcript.txt').write_text(txt + ('\n' if txt else ''), encoding='utf-8')
    (destination/'subtitles.srt').write_text(srt + ('\n' if srt else ''), encoding='utf-8')
    (destination/'transcript.json').write_text(json.dumps({'language': language, 'method': method, 'segments': segments}, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')

def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--media', type=Path, help='Existing local audio/video file')
    source.add_argument('--segments', type=Path, help='JSON list: [{"start":0,"end":2,"text":"Hello"}]')
    p.add_argument('--model', default='small', help='Locally cached model identifier or directory; no downloads')
    p.add_argument('--language', default=None, help='Source language code, e.g. ru')
    p.add_argument('--out-dir', type=Path, required=True, help='New directory; existing output is never overwritten')
    args = p.parse_args()
    try:
        if args.segments:
            segments = json.loads(args.segments.read_text(encoding='utf-8'))
            language, method = args.language, 'supplied_segments'
        else:
            if not args.media.is_file():
                raise ValueError('Local media file not found')
            try:
                from faster_whisper import WhisperModel
            except ImportError:
                raise ValueError('faster-whisper is not installed. Use an available transcription tool or install dependencies with approval.') from None
            model = WhisperModel(args.model, device='cpu', compute_type='int8', local_files_only=True)
            stream, info = model.transcribe(str(args.media), language=args.language, vad_filter=True)
            segments = [{'start': s.start, 'end': s.end, 'text': s.text} for s in stream if s.text.strip()]
            language, method = info.language, 'local_faster_whisper'
        export(segments, args.out_dir, language, method)
        print(f'{len(segments)} segments; output: {args.out_dir}')
    except (ValueError, OSError, KeyError, RuntimeError) as exc:
        p.exit(1, f'Error: {exc}\n')

if __name__ == '__main__':
    main()
