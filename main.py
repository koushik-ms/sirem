"""
CLI interface for silence detection in video files.
"""

import json
import sys
from pathlib import Path

import click

from silence_detector import SilenceDetector, format_output


@click.command()
@click.argument("video_file", type=click.Path(exists=True))
@click.option(
    "--min-interval",
    "-m",
    default=5.0,
    type=float,
    help="Minimum interval length in seconds (default: 5.0)",
)
@click.option(
    "--threshold",
    "-t",
    default=-40.0,
    type=float,
    help="RMS amplitude threshold in dB (default: -40.0)",
)
@click.option(
    "--padding",
    "-p",
    default=0.0,
    type=float,
    help="Seconds of silence to ignore on each end of interval (default: 0.0)",
)
@click.option(
    "--output",
    "-o",
    type=click.Path(),
    help="Optional output file for results (JSON format)",
)
@click.option(
    "--quiet",
    "-q",
    is_flag=True,
    help="Suppress progress messages",
)
def detect_silence(
    video_file: str,
    min_interval: float,
    threshold: float,
    padding: float,
    output: str,
    quiet: bool,
):
    """
    Detect silence intervals in a video file.

    VIDEO_FILE: Path to the video file to analyze

    Output format: [[start_sec, end_sec], ...] where times are in seconds
    with millisecond precision (3 decimal places). Both start and end times are inclusive.

    Examples:

    \b
    # Basic usage with default 5-second minimum interval
    uv run main.py video.mp4

    \b
    # Find intervals shorter than 2 seconds
    uv run main.py video.mp4 --min-interval 2.0

    \b
    # Save results to file and show output
    uv run main.py video.mp4 --output results.json

    \b
    # Use custom RMS threshold and suppress progress
    uv run main.py video.mp4 --threshold -35.0 --quiet

    \b
    # Ignore 1 second padding on each end of intervals
    uv run main.py video.mp4 --min-interval 10 --padding 1.0
    """
    try:
        detector = SilenceDetector(threshold_db=threshold)
        intervals = detector.detect_silence_in_video(
            video_file,
            min_interval_length=min_interval,
            padding=padding,
            show_progress=not quiet,
        )

        # Format and display output
        output_json = format_output(intervals)
        click.echo(output_json)

        # Save to file if requested
        if output:
            output_path = Path(output)
            output_path.write_text(output_json)
            if not quiet:
                click.echo(f"\nResults saved to {output_path.absolute()}", err=True)

    except FileNotFoundError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except RuntimeError as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)
    except Exception as e:
        click.echo(f"Unexpected error: {e}", err=True)
        sys.exit(1)


if __name__ == "__main__":
    detect_silence()
