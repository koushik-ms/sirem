"""
Video processing module for SIREM.

Handles creation of new videos with silence intervals shrunk to minimum interval size.
"""

from pathlib import Path
from typing import List, Optional, Tuple

from moviepy import VideoFileClip, concatenate_videoclips
from moviepy import vfx
from tqdm import tqdm


def resolve_output_path(input_path: str, output_arg: Optional[str]) -> str:
    """
    Resolve output video path based on input and output argument.

    Args:
        input_path: Original video file path
        output_arg: Output path argument (can be None, directory, or file path)

    Returns:
        Resolved output file path
    """
    input_path = Path(input_path)

    if output_arg is None:
        return str(Path.cwd() / f"{input_path.stem}_sirem{input_path.suffix}")

    output_path = Path(output_arg)

    if output_path.is_dir():
        return str(output_path / f"{input_path.stem}_sirem{input_path.suffix}")

    return str(output_path)


def calculate_speed_factor(duration: float, target_duration: float) -> float:
    """
    Calculate speed factor to shrink duration to target.

    Args:
        duration: Current duration in seconds
        target_duration: Target duration in seconds

    Returns:
        Speed factor (>1 means faster, <1 means slower)
    """
    if target_duration <= 0:
        raise ValueError("Target duration must be positive")
    if duration <= 0:
        raise ValueError("Duration must be positive")

    return duration / target_duration


def shrink_silence_intervals(
    video_path: str,
    intervals: List[List[float]],
    min_interval: float,
    padding: float = 0.0,
    output_path: Optional[str] = None,
    show_progress: bool = True,
) -> Tuple[str, List[dict]]:
    """
    Create new video with silence intervals shrunk to min_interval size.

    Args:
        video_path: Input video file path
        intervals: Silence intervals [[start, end], ...] in seconds
        min_interval: Target minimum interval length after shrinking
        padding: Seconds of silence to ignore on each end
        output_path: Output path (None = auto-generate in current directory)
        show_progress: Whether to show progress messages

    Returns:
        Tuple of (output_path, list of processing info dicts)

    Raises:
        FileNotFoundError: If input video doesn't exist
        RuntimeError: If video processing fails
    """
    if show_progress:
        print(f"Loading video: {Path(video_path).name}...")

    try:
        video = VideoFileClip(video_path)
    except Exception as e:
        raise RuntimeError(f"Failed to load video: {e}")

    total_duration = video.duration
    processing_info = []

    if not intervals:
        if show_progress:
            print("No silence intervals found. Copying original video unchanged.")

        if output_path is None:
            output_path = resolve_output_path(video_path, None)

        if show_progress:
            print(f"Writing video to: {output_path}")

        try:
            video.write_videofile(output_path)
        except Exception as e:
            raise RuntimeError(f"Failed to write video: {e}")
        finally:
            video.close()

        processing_info.append(
            {
                "action": "copy_original",
                "reason": "no_silence_intervals",
            }
        )

        return output_path, processing_info

    sorted_intervals = sorted(intervals, key=lambda x: x[0])

    needs_shrinking = False
    for start, end in sorted_intervals:
        effective_start = start + padding
        effective_end = end - padding
        effective_duration = effective_end - effective_start

        if effective_duration > min_interval:
            needs_shrinking = True
            break

    if not needs_shrinking:
        if show_progress:
            print(
                "No intervals need shrinking (all <= min_interval). Copying original video unchanged."
            )

        if output_path is None:
            output_path = resolve_output_path(video_path, None)

        if show_progress:
            print(f"Writing video to: {output_path}")

        try:
            video.write_videofile(output_path)
        except Exception as e:
            raise RuntimeError(f"Failed to write video: {e}")
        finally:
            video.close()

        processing_info.append(
            {
                "action": "copy_original",
                "reason": "no_shrinking_needed",
                "intervals_count": len(sorted_intervals),
            }
        )

        return output_path, processing_info

    if output_path is None:
        output_path = resolve_output_path(video_path, None)

    if show_progress:
        print(f"Creating shrunk video: {output_path}")
        print(f"Original duration: {total_duration:.2f}s")

    clips = []
    current_time = 0.0
    target_current_time = 0.0

    segment_info = []

    # Calculate total segments for progress bar
    total_segments = len(sorted_intervals) * 2 + 1

    with tqdm(
        total=total_segments, desc="Processing segments", unit="seg", leave=True
    ) as pbar:
        for idx, (start, end) in enumerate(sorted_intervals):
            effective_start = start + padding
            effective_end = end - padding

            if current_time < effective_start:
                before_clip = video.subclipped(current_time, effective_start)
                clips.append(before_clip)
                pbar.update(1)

                segment_duration = effective_start - current_time
                target_end = target_current_time + segment_duration
                segment_info.append(
                    {
                        "num": idx * 2 + 1,
                        "orig_start": current_time,
                        "orig_end": effective_start,
                        "target_start": target_current_time,
                        "target_end": target_end,
                        "action": "unchanged",
                    }
                )
                target_current_time = target_end

            effective_duration = effective_end - effective_start

            if effective_duration > min_interval:
                speed_factor = calculate_speed_factor(effective_duration, min_interval)

                silence_clip = video.subclipped(effective_start, effective_end)
                silence_clip = silence_clip.with_effects(
                    [vfx.MultiplySpeed(speed_factor)]
                )

                clips.append(silence_clip)
                pbar.update(1)

                new_duration = effective_duration / speed_factor
                processing_info.append(
                    {
                        "interval": [start, end],
                        "effective": [effective_start, effective_end],
                        "original_duration": effective_duration,
                        "target_duration": min_interval,
                        "speed_factor": speed_factor,
                        "new_duration": new_duration,
                    }
                )

                target_end = target_current_time + new_duration
                segment_info.append(
                    {
                        "num": idx * 2 + 2,
                        "orig_start": effective_start,
                        "orig_end": effective_end,
                        "target_start": target_current_time,
                        "target_end": target_end,
                        "action": "shrunk",
                        "orig_duration": effective_duration,
                        "new_duration": new_duration,
                        "speed_factor": speed_factor,
                    }
                )
                target_current_time = target_end

                current_time = effective_end
            else:
                silence_clip = video.subclipped(effective_start, effective_end)
                clips.append(silence_clip)
                pbar.update(1)

                target_end = target_current_time + effective_duration
                segment_info.append(
                    {
                        "num": idx * 2 + 2,
                        "orig_start": effective_start,
                        "orig_end": effective_end,
                        "target_start": target_current_time,
                        "target_end": target_end,
                        "action": "unchanged",
                    }
                )
                target_current_time = target_end

                processing_info.append(
                    {
                        "interval": [start, end],
                        "effective": [effective_start, effective_end],
                        "original_duration": effective_duration,
                        "action": "unchanged",
                    }
                )

                current_time = effective_end

        if current_time < total_duration:
            after_clip = video.subclipped(current_time, total_duration)
            clips.append(after_clip)
            pbar.update(1)

            segment_duration = total_duration - current_time
            target_end = target_current_time + segment_duration
            segment_info.append(
                {
                    "num": len(clips),
                    "orig_start": current_time,
                    "orig_end": total_duration,
                    "target_start": target_current_time,
                    "target_end": target_end,
                    "action": "unchanged",
                }
            )

    if show_progress:
        print("\nSegment Summary:")
        print(f"{'#':>3} {'Original':>20} {'Target':>20} {'Action':>15}")
        print("-" * 60)
        for seg in segment_info:
            if seg["action"] == "shrunk":
                action = f"shrunk {seg['speed_factor']:.2f}x"
            else:
                action = "unchanged"
            print(
                f"{seg['num']:>3} {seg['orig_start']:.2f}-{seg['orig_end']:.2f}s "
                f"{seg['target_start']:.2f}-{seg['target_end']:.2f}s {action:>15}"
            )
        print("")

    if show_progress:
        print("Concatenating segments...")

    final_clip = concatenate_videoclips(clips, method="chain")

    new_duration = final_clip.duration
    if show_progress:
        print(
            f"New duration: {new_duration:.2f}s (was {total_duration:.2f}s, saved {total_duration - new_duration:.2f}s)"
        )
        print("Writing video...")

    try:
        final_clip.write_videofile(output_path)
    except Exception as e:
        raise RuntimeError(f"Failed to write video: {e}")
    finally:
        video.close()
        final_clip.close()
        for clip in clips:
            clip.close()

    if show_progress:
        print(f"Done! Output saved to: {output_path}")

    return output_path, processing_info

    sorted_intervals = sorted(intervals, key=lambda x: x[0])

    needs_shrinking = False
    for start, end in sorted_intervals:
        effective_start = start + padding
        effective_end = end - padding
        effective_duration = effective_end - effective_start

        if effective_duration > min_interval:
            needs_shrinking = True
            break

    if not needs_shrinking:
        if show_progress:
            print(
                "No intervals need shrinking (all <= min_interval). Copying original video unchanged."
            )

        if output_path is None:
            output_path = resolve_output_path(video_path, None)

        if show_progress:
            print(f"Writing video to: {output_path}")

        try:
            video.write_videofile(output_path)
        except Exception as e:
            raise RuntimeError(f"Failed to write video: {e}")
        finally:
            video.close()

        processing_info.append(
            {
                "action": "copy_original",
                "reason": "no_shrinking_needed",
                "intervals_count": len(sorted_intervals),
            }
        )

        return output_path, processing_info

    if output_path is None:
        output_path = resolve_output_path(video_path, None)

    if show_progress:
        print(f"Creating shrunk video: {output_path}")
        print(f"Original duration: {total_duration:.2f}s")

    clips = []
    current_time = 0.0

    for idx, (start, end) in enumerate(sorted_intervals):
        effective_start = start + padding
        effective_end = end - padding

        if current_time < effective_start:
            before_clip = video.subclip(current_time, effective_start)
            clips.append(before_clip)

            if show_progress:
                print(
                    f"  Segment {idx * 2 + 1}: {current_time:.2f}s - {effective_start:.2f}s (unchanged)"
                )

        effective_duration = effective_end - effective_start

        if effective_duration > min_interval:
            speed_factor = calculate_speed_factor(effective_duration, min_interval)

            silence_clip = video.subclipped(effective_start, effective_end)
            silence_clip = silence_clip.with_effects([vfx.MultiplySpeed(speed_factor)])

            clips.append(silence_clip)

            new_duration = effective_duration / speed_factor
            processing_info.append(
                {
                    "interval": [start, end],
                    "effective": [effective_start, effective_end],
                    "original_duration": effective_duration,
                    "target_duration": min_interval,
                    "speed_factor": speed_factor,
                    "new_duration": new_duration,
                }
            )

            if show_progress:
                print(
                    f"  Segment {idx * 2 + 2}: {effective_start:.2f}s - {effective_end:.2f}s "
                    f"({effective_duration:.2f}s → {new_duration:.2f}s, {speed_factor:.2f}x)"
                )

            current_time = effective_end
        else:
            silence_clip = video.subclip(effective_start, effective_end)
            clips.append(silence_clip)

            if show_progress:
                print(
                    f"  Segment {idx * 2 + 2}: {effective_start:.2f}s - {effective_end:.2f}s (unchanged, <= min_interval)"
                )

            processing_info.append(
                {
                    "interval": [start, end],
                    "effective": [effective_start, effective_end],
                    "original_duration": effective_duration,
                    "action": "unchanged",
                }
            )

            current_time = effective_end

    if current_time < total_duration:
        after_clip = video.subclip(current_time, total_duration)
        clips.append(after_clip)

        if show_progress:
            print(
                f"  Segment {len(clips)}: {current_time:.2f}s - {total_duration:.2f}s (unchanged)"
            )

    if show_progress:
        print("Concatenating segments...")

    final_clip = concatenate_videoclips(clips, method="chain")

    new_duration = final_clip.duration
    if show_progress:
        print(
            f"New duration: {new_duration:.2f}s (was {total_duration:.2f}s, saved {total_duration - new_duration:.2f}s)"
        )
        print("Writing video...")

    try:
        final_clip.write_videofile(output_path)
    except Exception as e:
        raise RuntimeError(f"Failed to write video: {e}")
    finally:
        video.close()
        final_clip.close()
        for clip in clips:
            clip.close()

    if show_progress:
        print(f"Done! Output saved to: {output_path}")

    return output_path, processing_info
