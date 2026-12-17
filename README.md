# Borescope camera video stream rewriter

This tool rewrites the video stream from a wi-fi borescope camera as described
in my blog post [Rewriting the video stream from a wi-fi borescope camera](https://mplough.github.io/2019/12/14/borescope.html).

It fixes the borescope's intentional stream corruption and produces output
suitable for use in standard video tools such as `ffmpeg` that read MJPEG
streams.  Credit for [identifying the method of intentional
corruption](https://mkarr.github.io/20200616_boroscope) goes to Michael Karr et
al.

# Dependencies
## Run
This tool runs on POSIX systems.  So far, macOS is tested.

## Build
The [ragel](http://www.colm.net/open-source/ragel/) regular language parser
generator must be installed.

On macOS, install `ragel` with [Homebrew](https://brew.sh/):
```bash
brew install ragel
```

Build by running `make borescope_stream`.

# Usage

This program is designed to be used in a pipeline.  It accepts a stream on
stdin and writes raw or transformed data to stdout.  It writes parsed headers
and image information to stderr.

The following pipeline acquires video from the camera, logs the raw stream to a
file for later playback, rewrites the stream in real time, and displays video.
This example uses a named pipe. The Python example below uses stdin.

Note that `ffplay` is only required if you want to watch the video with
`ffplay`.  Feel free to not watch the video, or to replace `ffplay` with
your preferred tool for viewing MJPEG streams.

```bash
mkfifo vid.fifo
nc 192.168.10.123 7060 \
    | tee v.log \
    | /path/to/borescope_stream --jpeg >vid.fifo & \
    ffplay -hide_banner -loglevel error -f mjpeg vid.fifo
```

## Command-line options
- `--jpeg` - write stripped JPEG stream to stdout.
- `--write-files` - write stripped JPEG frames from the input stream to
  individually numbered files.

## DEPSTECH WF010/020

This fork adds an optional Python 3 filter for cameras that split a JPEG
across several records. Both filters work locally without the vendor app.
Connect to the camera's Wi-Fi first. Check that the route to the camera
uses that interface. The examples use the address observed on our unit.

### Try it on Linux

```sh
sudo apt install build-essential ragel python3 netcat-openbsd ffmpeg
make borescope_stream
python3 -m unittest discover -s tests -v
nc 192.168.10.123 7060 | python3 wf010.py | ffplay -f mjpeg -i pipe:0
```

The Python filter needs only the standard library. The build step is for
the original C++ decoder. To compare both filters on the same private
capture, replay the raw file from the usage example above.

```sh
./borescope_stream --jpeg < v.log 2>headers.log | ffmpeg -v warning -f mjpeg -i pipe:0 -frames:v 30 -f framemd5 original.md5
python3 wf010.py < v.log | ffmpeg -v warning -f mjpeg -i pipe:0 -frames:v 30 -f framemd5 grouped.md5
```

Check decoder warnings and inspect images alongside the hashes. A dropped
image shifts subsequent comparisons. A capture stopped mid-record produces
a truncation error from the Python filter. Keep recordings and logs private.

### How the filters differ

The Ragel decoder corrects one byte per record. The experimental Python
filter implements OpenScope method D with a strict end-marker check.

1. Read the 41-byte header including `BoundaryS`. Read the little-endian
   32-bit payload length at offset 13 and sequence number at offset 21.
   Consume exactly that length and verify the nine-byte `BoundaryE` trailer.
2. Start an image at a payload beginning with `FF D8`. Join continuations
   until the next start or clean EOF. This adds one image of latency.
   Drop unfinished groups on sequence gaps and ignore orphan continuations.
3. Invert the byte at zero-based index `len(group) // 2` **before** removing
   padding. Keep through the last `FF D9` only if all following bytes are zero.
   Skip groups without a usable end marker. Marker checks alone cannot
   establish that the JPEG decodes correctly.

Malformed records stop the filter. Limits are 2 MB per payload and 16
records or 3 MB per image. These are implementation limits.

### Observations from one WF010/020 unit

The camera delivered 1024×768 baseline JPEG with 4:2:2 sampling over TCP.
In one 100-record sample, 84 groups closed at a subsequent start. Of these,
70 used one record and 14 used two. Only 67 contained an end marker.
Sequence numbers were continuous. Up to ten trailing zero bytes were seen.

A separate capture yielded 100 single-record groups with end markers.
The original decoder produced 30 distinct frames without FFmpeg overread
or missing-end warnings. That sample cannot establish which method works
best for fragmented images. The tests use synthetic records.

The original revision `42560e0` built with Ragel 6.10 and GCC 12.2 on
Linux x86-64. On Linux ARM64 with GCC 14.2 the build needed
`-include stdint.h` for `uint32_t`. This fork includes that header directly.
