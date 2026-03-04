# Sirem - Silence Detection for Video Files

A fast and accurate Python tool for detecting silence intervals in video files using RMS (Root Mean Square) amplitude thresholding.

## Features

- **Silence Detection**: Identifies silent intervals in video audio tracks
- **Configurable Thresholds**: Customize RMS amplitude threshold and minimum interval length
- **Millisecond Precision**: Returns timestamps with millisecond precision (3 decimal places)
- **Progress Tracking**: Visual feedback during processing with progress bar
- **Flexible Output**: Print to stdout or save results to JSON file
- **Efficient Processing**: Uses librosa for optimized audio analysis

## Installation

### Prerequisites
- Python 3.12 or higher
- FFmpeg (for audio extraction from video files)

### Setup

1. Navigate to the project directory:
```bash
cd sirem
```

2. Install dependencies:
```bash
uv sync
```

This command creates a virtual environment at `.venv/` and installs all dependencies with exact versions from `uv.lock`.

## Usage

### Basic Usage

Detect silence intervals with default settings (5-second minimum):
```bash
uv run main.py path/to/video.mp4
```

Output format: `[[start_sec, end_sec], [start_sec, end_sec], ...]`

Example output:
```json
[
  [12.345, 18.567],
  [45.123, 52.890],
  [120.000, 135.500]
]
```

### Command-Line Options

#### Minimum Interval Length
Filter out silence intervals shorter than the specified duration:
```bash
uv run main.py video.mp4 --min-interval 2.0
# or
uv run main.py video.mp4 -m 2.0
```

Default: 5.0 seconds

#### RMS Amplitude Threshold
Customize the silence detection threshold (in dB):
```bash
uv run main.py video.mp4 --threshold -35.0
# or
uv run main.py video.mp4 -t -35.0
```

Default: -40.0 dB (lower values = stricter silence detection)

#### Output File
Save results to a JSON file instead of just printing to stdout:
```bash
uv run main.py video.mp4 --output results.json
# or
uv run main.py video.mp4 -o results.json
```

#### Quiet Mode
Suppress progress messages:
```bash
uv run main.py video.mp4 --quiet
# or
uv run main.py video.mp4 -q
```

#### Padding
Ignore seconds of silence on each end of detected intervals:
```bash
uv run main.py video.mp4 --padding 1.0
# or
uv run main.py video.mp4 -p 1.0
```

With padding, both interval detection and output are affected:
- **Detection**: An interval must be at least `min_interval + 2*padding` seconds long
- **Output**: The timestamps exclude the padding from both ends

For example, with `--min-interval 10 --padding 1`:
- An interval needs to be at least 12 seconds long (10 + 2×1)
- The output timestamps skip the first and last 1 second

Default: 0.0 seconds (no padding)

### Combined Examples

Find all silence intervals longer than 3 seconds with stricter threshold:
```bash
uv run main.py video.mp4 --min-interval 3.0 --threshold -35.0 --output silence_intervals.json
```

Process multiple videos:
```bash
for video in ~/Videos/*.mp4; do
  echo "Processing $video..."
  uv run main.py "$video" --min-interval 2.0 --output "$(basename "$video" .mp4)_silences.json"
done
```

### Shrinking Silence Intervals

Create a new video with silence intervals shrunk to minimum interval size by speeding up both video and audio:

```bash
uv run main.py video.mp4 --output-video shrunk.mp4 --min-interval 10 --padding 1.0
```

This will:
1. Detect silence intervals using the specified threshold and padding
2. For each interval longer than `min_interval` (after padding): speed up the segment to shrink it to `min_interval` duration
3. Concatenate all segments (non-silence + modified silence) into a new video
4. Output the shrunk video with audio speed-adjusted accordingly

**Example:**
- Silence detected: 30 seconds (from t=100 to t=130)
- min-interval: 10 seconds, padding: 1 second
- Effective duration after padding: 28 seconds (t=101 to t=129)
- Speed factor: 28 / 10 = 2.8x
- Result: 28 seconds compressed to 10 seconds in final video

**Options:**
```bash
# Output to specific file
uv run main.py video.mp4 --output-video my_shrunk_video.mp4 --min-interval 10

# Output to directory (auto-generates filename)
uv run main.py video.mp4 --output-video ./output_dir/ --min-interval 5

# Output to current directory with auto-generated name
uv run main.py video.mp4 --output-video --min-interval 5
# Creates: video_srem.mp4 (auto-generated)
```

**Note:** If no intervals need shrinking (all are already <= min_interval), the original video is copied unchanged.

## Algorithm Details

### How It Works

1. **Audio Extraction**: Extracts audio track from video file using FFmpeg (via librosa)
2. **RMS Calculation**: Computes Root Mean Square amplitude for overlapping audio frames
3. **Thresholding**: Identifies frames with RMS below the specified dB threshold
4. **Interval Merging**: Groups consecutive silence frames into continuous intervals
5. **Filtering**: Removes intervals shorter than (minimum interval length + 2×padding)
6. **Padding Application**: Trims padding seconds from each end of remaining intervals
7. **Rounding**: Rounds timestamps to millisecond precision (3 decimal places)

### Parameters

- **Frame Length**: 2048 samples (default) - affects frequency resolution
- **Hop Length**: 512 samples (default) - affects temporal resolution
- **RMS Threshold**: -40.0 dB (default) - defines what counts as "silence"
  - Lower values (e.g., -50 dB) = stricter (less silence detected)
  - Higher values (e.g., -30 dB) = looser (more silence detected)
- **Minimum Interval**: 5.0 seconds (default) - minimum duration to detect as silence
- **Padding**: 0.0 seconds (default) - seconds to ignore/trim from each end
  - Affects both interval filtering and output timestamps

### Output Format

All intervals are inclusive on both ends:
- `[start_time, end_time]` represents silence from `start_time` to `end_time` seconds
- Both timestamps are included in the interval

## Architecture

### Project Structure

```
sirem/
├── main.py                 # CLI entry point with Click
├── silence_detector.py    # Core silence detection logic
├── video_processor.py     # Video shrinking and processing
├── README.md              # This file
├── AGENTS.md              # Development tracking and architecture
├── pyproject.toml         # Project metadata and dependencies
├── .gitignore             # Git ignore rules (includes dist/)
└── dist/                  # Temporary files (gitignored)
```

### Core Classes

#### `SilenceDetector`
Main class for silence detection functionality.

**Methods:**
- `__init__(threshold_db, frame_length, hop_length)` - Initialize detector
- `extract_audio_from_video(video_path)` - Extract audio from video file
- `detect_silence(audio, sr, min_interval_length, padding)` - Detect silence intervals with optional padding
- `detect_silence_in_video(video_path, min_interval_length, padding, show_progress)` - Complete pipeline with padding support

#### `shrink_silence_intervals()`
Function to create a new video with silence intervals shrunk to minimum size.

**Parameters:**
- `video_path` - Input video file path
- `intervals` - List of [start, end] silence intervals
- `min_interval` - Target minimum interval length
- `padding` - Seconds to exclude from each end
- `output_path` - Output video path (None for auto-generated)
- `show_progress` - Show progress messages

**Returns:** Tuple of (output_path, processing_info_list)

## Testing

### Test with Sample Video

The project includes testing against OBS recordings in `~/Videos/OBS/`:

```bash
# Detect 5-second+ silence intervals
uv run main.py ~/Videos/OBS/2026-03-03\ 22-14-39.mp4

# Find shorter intervals
uv run main.py ~/Videos/OBS/2026-03-03\ 22-14-39.mp4 --min-interval 1.0

# Save results
uv run main.py ~/Videos/OBS/2026-03-03\ 22-14-39.mp4 --output test_results.json
```

## Troubleshooting

### FFmpeg Not Found
Error: `FFmpeg not found`

Solution: Install FFmpeg on your system:
```bash
# macOS
brew install ffmpeg

# Ubuntu/Debian
sudo apt-get install ffmpeg

# Windows
choco install ffmpeg
```

### Video File Not Found
Error: `Video file not found: ...`

Solution: Verify the video file path exists and is readable.

### Audio Extraction Failed
Error: `Failed to extract audio from video: ...`

Possible causes:
- Video format not supported by FFmpeg
- Corrupted video file
- Insufficient permissions

### No Silence Detected
If no silence intervals are returned:
1. Try lowering the threshold: `--threshold -50.0`
2. Try lowering the minimum interval: `--min-interval 1.0`
3. Verify the video actually contains silent sections

## Performance

Processing time depends on:
- Video duration
- Audio sample rate
- System hardware

For reference, a 260MB video file (~2-3 minutes) typically processes in 5-15 seconds on modern hardware.

## Known Limitations

- Requires FFmpeg for video to audio conversion
- Memory usage scales with video duration (full audio loaded into memory)
- Currently processes audio as mono (stereo files are mixed to mono)
- RMS thresholding may not work well for all audio types (e.g., music with quiet passages)

## Future Improvements

- Add alternative detection methods (spectral centroid, zero-crossing rate)
- Support for multi-threaded processing
- Streaming/chunked processing to reduce memory usage
- GUI application
- Batch processing utilities
- Advanced filtering options

## License

See LICENSE file for details.

## Development

See `AGENTS.md` for development notes, architecture decisions, and testing results.
