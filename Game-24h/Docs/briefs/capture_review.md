[Русский · машинный перевод](capture_review.ru.md)

<!-- archive -->

Build your own sandbox `caprev`. Record a 60 second and a 10 second clip with the test map and check with ffprobe and by decoding: exact frame count and rate, resolution, colour tags, duplicated or missing frames (frame differences of a constantly moving object must be even), gamma against a screenshot, audio/video sync at the start and at the end, events.json times, clean exit code, behaviour with a bad parameter value, with an existing output file, with a missing folder, with spaces in the path, when ffmpeg is missing. Measure recorded frames per second. Repeat with a packaged build if one can be made. Check every parameter name of TASK.md section 5. Remove your sandbox at the end.
