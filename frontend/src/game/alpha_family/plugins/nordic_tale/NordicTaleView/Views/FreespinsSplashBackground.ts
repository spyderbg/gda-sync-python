// Egt::Game::AlphaFamily::FreespinsSplashBackground (NordicTaleView/Views/FreespinsSplashBackground.h): the free spins
// splashes' background, shared by FreeRoundOverlayView and HoldAndSpinRoundOverlayView: its intro movie
// (anim_background), then its loop, a still middle (image_background_loop_mid) framed by four looping movies (the
// topper, left, right and footer).

import type { sentinel } from '@game/hat_libs/egt_hpp/sentinel';
import * as tweeny from '@game/hat_libs/tweeny/tweeny';
import { AnimElement } from '@game/engine/GameVideoCtrl/ViewElements/AnimElement';
import type { ElementsList } from '@game/engine/GameVideoCtrl/ViewElements/ElementsList';
import { ImageElement } from '@game/engine/GameVideoCtrl/ViewElements/ImageElement';

export const AnimIntroId = 'anim_background';
export const ImageLoopMidId = 'image_background_loop_mid';
export const AnimLoopTopperId = 'anim_background_loop_topper';
export const AnimLoopLeftId = 'anim_background_loop_left';
export const AnimLoopRightId = 'anim_background_loop_right';
export const AnimLoopFooterId = 'anim_background_loop_footer';

export const LoopAnimIds = [
  AnimLoopTopperId, AnimLoopLeftId, AnimLoopRightId, AnimLoopFooterId];

export const AllLayerIds = [
  AnimIntroId, ImageLoopMidId, AnimLoopTopperId, AnimLoopLeftId, AnimLoopRightId, AnimLoopFooterId];

// Matches RssImagesSeqData ANIM_FREESPINS_INTRO_BACKGROUND (80 frames, frameTime 42).
export const IntroFrameTime: tweeny.duration_t = 42;
export const IntroFrameCount = 80;
export const IntroDuration: tweeny.duration_t = IntroFrameTime * IntroFrameCount;

export function SetLoopLayersHidden(elements: ElementsList, hidden: boolean) {
  elements.SetHidden(hidden, [ImageLoopMidId]);
  elements.SetHidden(hidden, LoopAnimIds);
}

export function PlayLoopLayers(elements: ElementsList) {
  elements.Get(AnimIntroId, AnimElement).SetHidden(true);
  elements.Get(AnimIntroId, AnimElement).Stop();

  elements.Get(ImageLoopMidId, ImageElement).SetHidden(false);

  for (const id of LoopAnimIds) {
    const anim = elements.Get(id, AnimElement);
    anim.SetHidden(false);
    anim.Stop();
    anim.Rewind();
    anim.Play();
  }
}

export function PlayIntroThenLoop(elements: ElementsList) {
  SetLoopLayersHidden(elements, true);

  const animIntro = elements.Get(AnimIntroId, AnimElement);
  animIntro.SetHidden(false);
  animIntro.Stop();
  animIntro.Rewind();
  animIntro.Play();
}

export function MakeSwitchToLoopAction(elements: ElementsList, sentinel: sentinel) {
  const action = tweeny.delay(IntroDuration, sentinel);
  action.on_end.connect(() => {
    PlayLoopLayers(elements);
  });
  return action;
}
