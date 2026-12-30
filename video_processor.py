import asyncio
from pathlib import Path

async def run_ffmpeg(cmd: list[str]):
	process = await asyncio.create_subprocess_exec(
		*cmd,
		stdout=asyncio.subprocess.PIPE,
		stderr=asyncio.subprocess.PIPE,
	)
	_, stderr = await process.communicate()
	if process.returncode != 0:
		raise RuntimeError(f"FFmpeg error: {stderr.decode(errors='ignore')}")

async def normalize_clip(input_path: Path, output_path: Path):
	""" bis 1 Sek. 16:9 fullhd 30fps"""
	output_path.parent.mkdir(parents=True, exist_ok=True)
	cmd = [
		"ffmpeg", "-y",
		"-i", str(input_path),
		"-t", "1",
		"-vf", "scale=1920:1080:force_original_aspect_ratio=decrease,pad=1920:1080:(ow-iw)/2:(oh-ih)/2,setsar=1,fps=30",
		"-c:v", "libx264", "-preset", "slow", "-crf", "18",
		"-c:a", "aac", "-b:a", "192k", "-ar", "44100", "-ac", "2",
		"-movflags", "+faststart",
		str(output_path),
	]
	await run_ffmpeg(cmd)

async def merge_clips(clip_paths: list[str], output_path:Path) -> Path:
	list_file = output_path.with_suffix(".txt")
	with open(list_file, "w", encoding="utf-8") as f:
		for p in clip_paths:
			abs_path = Path(p).resolve()
			f.write(F"file '{abs_path}'\n")

	try:
		cmd = [
			"ffmpeg", "-y",
			"-f", "concat", "-safe", "0",
			"-i", str(list_file),
			"-c", "copy",
			str(output_path),
		]
		await run_ffmpeg(cmd)
		return output_path
	finally:
		list_file.unlink(missing_ok=True)