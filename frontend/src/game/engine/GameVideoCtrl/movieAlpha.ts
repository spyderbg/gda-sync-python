import type { MovieAlphaFormat } from '../../../types';

// A packed alpha movie stores its premultiplied picture and a grayscale mask in one frame: the mask as large as the
// picture below it (valpha), above it (valpha-top), to its right (halpha) or to its left (halpha-left); or, in
// halpha-rotated-<width>, turned a quarter clockwise and scaled to that width and the picture's height, to its right.
const ROTATED = /^halpha-rotated-([1-9]\d{0,4})$/;
// The game engine's rotated layout: the picture is w * 1600 / 2226 of the frame's width w (a 16:10 picture beside its
// mask turned a quarter), the mask the rest, as MovieElement.cpp reads it.
export const NATIVE_ROTATED_ALPHA = 'halpha_rotated_16_10';

/** The width of the mask that the game engine finds in a halpha_rotated_16_10 frame this wide. */
export function nativeMaskWidth(frameWidth: number): number {
  return frameWidth - Math.floor(frameWidth * 1600 / 2226);
}

/** The format to declare a movie made in format with a picture this wide in: halpha_rotated_16_10 for a rotated mask
 * where the game engine finds the picture, to within 0.2 % of its width, or else format (as native_format). */
export function nativeMovieFormat<T extends string>(format: T, pictureWidth: number): T | typeof NATIVE_ROTATED_ALPHA {
  const mask = rotatedMaskWidth(format);
  if (mask === null || !(pictureWidth > 0)) return format;
  return Math.abs(Math.floor((pictureWidth + mask) * 1600 / 2226) - pictureWidth) * 500 <= pictureWidth ? NATIVE_ROTATED_ALPHA : format;
}

/** The width of a halpha-rotated-<width> movie's mask, or null for another format. */
export function rotatedMaskWidth(format: string | undefined): number | null {
  const match = ROTATED.exec(format ?? '');
  return match ? Number(match[1]) : null;
}

export function isMovieAlphaFormat(format: string | undefined): format is MovieAlphaFormat {
  return format === 'valpha' || format === 'valpha-top' || format === 'halpha' || format === 'halpha-left'
    || format === NATIVE_ROTATED_ALPHA || rotatedMaskWidth(format) !== null;
}

/** Where a packed frame's picture and mask are, in video pixels: the picture's size and position, the mask's position
 * and size, and whether the mask is turned a quarter clockwise. A frame too small for its layout has an empty picture. */
export function movieAlphaRects(videoWidth: number, videoHeight: number, format: MovieAlphaFormat) {
  const maskWidth = format === NATIVE_ROTATED_ALPHA ? nativeMaskWidth(videoWidth) : rotatedMaskWidth(format);
  if (maskWidth !== null) {
    const width = Math.max(0, videoWidth - maskWidth);
    return {
      width, height: videoHeight, pictureX: 0, pictureY: 0,
      alphaX: width, alphaY: 0, alphaWidth: maskWidth, alphaHeight: videoHeight, rotated: true,
    };
  }
  const horizontal = format === 'halpha' || format === 'halpha-left';
  const width = horizontal ? Math.floor(videoWidth / 2) : videoWidth;
  const height = horizontal ? videoHeight : Math.floor(videoHeight / 2);
  return {
    width, height,
    pictureX: format === 'halpha-left' ? width : 0,
    pictureY: format === 'valpha-top' ? height : 0,
    alphaX: format === 'halpha' ? width : 0,
    alphaY: format === 'valpha' ? height : 0,
    alphaWidth: width, alphaHeight: height, rotated: false,
  };
}

export type MovieAlphaRects = ReturnType<typeof movieAlphaRects>;

interface Snapshot { snapshot: CanvasRenderingContext2D; frame: CanvasRenderingContext2D | null }
const snapshots = new WeakMap<CanvasRenderingContext2D, Snapshot>();

function context(alpha: boolean) {
  return document.createElement('canvas').getContext('2d', { alpha, willReadFrequently: true });
}

function resize(context: CanvasRenderingContext2D, width: number, height: number) {
  if (context.canvas.width !== width || context.canvas.height !== height) {
    context.canvas.width = width;
    context.canvas.height = height;
  }
}

export function composeMovieAlpha(ctx: CanvasRenderingContext2D, video: HTMLVideoElement, rects: MovieAlphaRects) {
  const { width, height, pictureX, pictureY, alphaX, alphaY, alphaWidth, alphaHeight, rotated } = rects;
  const { width: outputWidth, height: outputHeight } = ctx.canvas;
  let state = snapshots.get(ctx);
  if (!state) {
    const snapshot = context(false);
    if (!snapshot) return;
    state = { snapshot, frame: null };
    snapshots.set(ctx, state);
  }
  const { snapshot } = state;
  const horizontal = rotated || pictureX !== alphaX;
  resize(snapshot, outputWidth * (horizontal ? 2 : 1), outputHeight * (horizontal ? 1 : 2));
  // Playback can advance between two draws from a video. Both tiles must come from the same snapshot.
  if (rotated) {
    // The frame is copied once, then its picture is scaled to the output and its mask turned back beside it.
    state.frame ??= context(false);
    const frame = state.frame;
    if (!frame) return;
    resize(frame, video.videoWidth, video.videoHeight);
    frame.drawImage(video, 0, 0);
    snapshot.drawImage(frame.canvas, pictureX, pictureY, width, height, 0, 0, outputWidth, outputHeight);
    snapshot.save();
    snapshot.translate(outputWidth, outputHeight);
    snapshot.rotate(-Math.PI / 2);
    snapshot.drawImage(frame.canvas, alphaX, alphaY, alphaWidth, alphaHeight, 0, 0, outputHeight, outputWidth);
    snapshot.restore();
  } else {
    const packedWidth = width * (horizontal ? 2 : 1);
    const packedHeight = height * (horizontal ? 1 : 2);
    snapshot.drawImage(video, 0, 0, packedWidth, packedHeight, 0, 0, snapshot.canvas.width, snapshot.canvas.height);
  }
  const alpha = snapshot.getImageData(rotated || alphaX ? outputWidth : 0, alphaY ? outputHeight : 0, outputWidth, outputHeight).data;
  const picture = snapshot.getImageData(pictureX ? outputWidth : 0, pictureY ? outputHeight : 0, outputWidth, outputHeight);
  // ImageData uses straight color. Divide out the alpha that was applied before encoding.
  for (let i = 0; i < alpha.length; i += 4) {
    const value = alpha[i];
    const factor = value ? 255 / value : 0;
    picture.data[i] *= factor;
    picture.data[i + 1] *= factor;
    picture.data[i + 2] *= factor;
    picture.data[i + 3] = value;
  }
  ctx.putImageData(picture, 0, 0);
}
