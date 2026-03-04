"""
Silence detection module for video files.

Uses RMS (Root Mean Square) amplitude thresholding to detect silence intervals in video audio.
"""

import json
import tempfile
from pathlib import Path
from typing import List, Tuple

import librosa
import numpy as np
from tqdm import tqdm


class SilenceDetector:
    """Detects silence intervals in video files."""

    def __init__(
        self,
        threshold_db: float = -40.0,
        frame_length: int = 2048,
        hop_length: int = 512,
    ):
        """
        Initialize the silence detector.

        Args:
            threshold_db: RMS amplitude threshold in dB (default: -40)
            frame_length: FFT frame length for analysis
            hop_length: Number of samples between successive frames
        """
        self.threshold_db = threshold_db
        self.frame_length = frame_length
        self.hop_length = hop_length

    def extract_audio_from_video(self, video_path: str) -> Tuple[np.ndarray, int]:
        """
        Extract audio from a video file.

        Args:
            video_path: Path to the video file

        Returns:
            Tuple of (audio_data, sample_rate)

        Raises:
            FileNotFoundError: If video file doesn't exist
            RuntimeError: If audio extraction fails
        """
        video_path = Path(video_path)
        if not video_path.exists():
            raise FileNotFoundError(f"Video file not found: {video_path}")

        try:
            # Use librosa to load audio directly from video
            # librosa will handle video file decoding via ffmpeg
            audio, sr = librosa.load(str(video_path), sr=None, mono=True)
            return audio, sr
        except Exception as e:
            raise RuntimeError(f"Failed to extract audio from video: {e}")

    def detect_silence(
        self,
        audio: np.ndarray,
        sr: int,
        min_interval_length: float = 5.0,
        padding: float = 0.0,
    ) -> List[List[float]]:
        """
        Detect silence intervals in audio using RMS amplitude thresholding.

        Args:
            audio: Audio time series
            sr: Sample rate
            min_interval_length: Minimum duration (in seconds) for silence intervals to keep
            padding: Seconds of silence to ignore on each end (both for matching and output)

        Returns:
            List of [start_time, end_time] pairs in seconds with millisecond precision

        Note:
            With padding, an interval must be at least (min_interval_length + 2*padding) seconds
            long to be detected. Output timestamps exclude the padding on both ends.
        """
        # Calculate RMS energy for each frame
        rms = librosa.feature.rms(
            y=audio, frame_length=self.frame_length, hop_length=self.hop_length
        )[0]

        # Convert RMS to dB scale
        rms_db = librosa.power_to_db(rms**2, ref=1.0)

        # Find frames below threshold
        silence_frames = rms_db < self.threshold_db

        # Convert frame indices to time
        times = librosa.frames_to_time(
            np.arange(len(silence_frames)), sr=sr, hop_length=self.hop_length
        )

        # Find transitions from sound to silence and vice versa
        transitions = np.diff(silence_frames.astype(int))
        silence_start_frames = np.where(transitions == 1)[0] + 1
        silence_end_frames = np.where(transitions == -1)[0] + 1

        # Handle edge cases
        if len(silence_frames) > 0 and silence_frames[0]:
            silence_start_frames = np.concatenate([[0], silence_start_frames])
        if len(silence_frames) > 0 and silence_frames[-1]:
            silence_end_frames = np.concatenate(
                [silence_end_frames, [len(silence_frames)]]
            )

        # Convert frame indices to time intervals
        silence_intervals = []
        for start_frame, end_frame in zip(silence_start_frames, silence_end_frames):
            start_time = times[start_frame]
            end_time = times[min(end_frame, len(times) - 1)]

            duration = end_time - start_time

            # With padding, interval must be at least min_interval_length + 2*padding
            effective_min_length = min_interval_length + 2 * padding

            # Filter by minimum interval length (including padding requirement)
            if duration >= effective_min_length:
                # Apply padding: trim padding seconds from each end
                padded_start = start_time + padding
                padded_end = end_time - padding

                # Round to 3 decimal places (millisecond precision)
                silence_intervals.append([round(padded_start, 3), round(padded_end, 3)])

        return silence_intervals

    def detect_silence_in_video(
        self,
        video_path: str,
        min_interval_length: float = 5.0,
        padding: float = 0.0,
        show_progress: bool = True,
    ) -> List[List[float]]:
        """
        Detect silence intervals in a video file.

        Args:
            video_path: Path to the video file
            min_interval_length: Minimum duration (in seconds) for silence intervals to keep
            padding: Seconds of silence to ignore on each end of detected intervals
            show_progress: Whether to show progress bar

        Returns:
            List of [start_time, end_time] pairs in seconds

        Raises:
            FileNotFoundError: If video file doesn't exist
            RuntimeError: If audio extraction fails
        """
        if show_progress:
            print(f"Extracting audio from {Path(video_path).name}...")

        audio, sr = self.extract_audio_from_video(video_path)

        if show_progress:
            print("Detecting silence intervals...")

        # Calculate number of frames for progress bar
        n_frames = len(audio) // self.hop_length + 1

        with tqdm(total=n_frames, desc="Analyzing audio", unit="frames") as pbar:
            silence_intervals = self.detect_silence(
                audio, sr, min_interval_length, padding=padding
            )
            pbar.update(n_frames)

        if show_progress:
            print(f"Found {len(silence_intervals)} silence interval(s)")

        return silence_intervals


def format_output(intervals: List[List[float]]) -> str:
    """
    Format silence intervals as JSON.

    Args:
        intervals: List of [start_time, end_time] pairs

    Returns:
        JSON string representation
    """
    return json.dumps(intervals, indent=2)
