// Egt::Game::AlphaFamily::ReelsOverlayView (NordicTaleView/Views/ReelsOverlayView.h/.cpp): the fire around the reels'
// frame, in four parts (anim_hs_reels_frame_fire_top, _bottom, _left and _right), shown while the hold and spin round
// plays.

import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import { Unless } from '@game/engine/GameCore/Common/Defensive';
import type { DrawList } from '@game/engine/GameVideoCtrl/DrawList';
import { AnimElement } from '@game/engine/GameVideoCtrl/ViewElements/AnimElement';
import type { ElementsList } from '@game/engine/GameVideoCtrl/ViewElements/ElementsList';
import { EReelsOverlayType, IReelsOverlayView, IReelsOverlayViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/IReelsOverlayView.bridge';
import { BaseView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/BaseView';

const ReelsOverlayViewId = 'ReelsOverlayView';

const AnimHsReelsFrameFireIds = [
  'anim_hs_reels_frame_fire_top',
  'anim_hs_reels_frame_fire_bottom',
  'anim_hs_reels_frame_fire_left',
  'anim_hs_reels_frame_fire_right',
];

function SetFrameFirePlaying(elements: ElementsList, playing: boolean) {
  for (const id of AnimHsReelsFrameFireIds) {
    const frameFire = elements.TryGet(id, AnimElement);
    if (Unless(frameFire)) continue;

    if (playing) {
      frameFire!.SetHidden(false);
      if (!frameFire!.IsPlaying()) {
        frameFire!.Rewind();
        frameFire!.Play();
      }
    } else {
      frameFire!.Stop();
      frameFire!.SetHidden(true);
    }
  }
}

export class ReelsOverlayView extends BaseView implements IReelsOverlayView {
  protected readonly m_events = new IReelsOverlayViewEvents();

  private m_type = EReelsOverlayType.Main;

  constructor() {
    super(ReelsOverlayViewId);
  }

  // BaseView
  Init(runtime: Runtime) {
    super.Init(runtime);

    this.RuntimeAdd(IReelsOverlayView, this);
    this.RuntimeAdd(IReelsOverlayView.Events, this.m_events);

    this.InitElementsList(ReelsOverlayViewId, () => this.OnElementsListLoaded());

    return true;
  }

  Deinit() {
    this.DeinitElementsList();

    this.RuntimeRemove(IReelsOverlayView);
    this.RuntimeRemove(IReelsOverlayView.Events);

    super.Deinit();
  }

  Draw(drawList: DrawList) {
    if (Unless(this.IsVisible())) return;

    // (C++ draws once into a dummy list to activate the lazy load: the browser's elements list loads in Init)

    super.Draw(drawList);
  }

  private AdjustType() {
    const isHoldAndSpin = this.m_type === EReelsOverlayType.HoldAndSpin;
    SetFrameFirePlaying(this.m_elementsList, isHoldAndSpin);
  }

  // IReelsOverlayView
  SetType(type: EReelsOverlayType) {
    this.m_type = type;

    this.AdjustType();
  }

  private OnElementsListLoaded() {
    this.AdjustType();
  }
}
