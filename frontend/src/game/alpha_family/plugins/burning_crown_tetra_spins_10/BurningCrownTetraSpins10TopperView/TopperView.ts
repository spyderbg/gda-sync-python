// Egt::Game::AlphaFamily::TopperView (BurningCrownTetraSpins10TopperView/TopperView.h/.cpp): the topper screen's
// picture, the background image of TopperView.json. C++ draws it once into a texture of the topper's resolution and
// then draws that texture each frame (the topper cache, for the frame rate); the browser draws the image each frame.

import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import type { DrawList } from '@game/engine/GameVideoCtrl/DrawList';
import { ImageElement } from '@game/engine/GameVideoCtrl/ViewElements/ImageElement';
import { type ITopperView, ITopperView as ITopperViewToken } from '@game/alpha_family/libs/AlphaFamily/Views/IOverlayViews.bridge';
import { BaseView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/BaseView';

const TopperViewId = 'TopperView';
const TopperBackgroundImageId = 'image_game_background';

export class TopperView extends BaseView implements ITopperView {
  constructor() {
    super(TopperViewId);
  }

  Init(runtime: Runtime) {
    super.Init(runtime);
    this.RuntimeAdd(ITopperViewToken, this);
    this.InitElementsList(TopperViewId, () => this.OnElementsListLoaded());
    return true;
  }

  Deinit() {
    // (C++ invalidates the topper cache here)
    this.DeinitElementsList();
    this.RuntimeRemove(ITopperViewToken);
  }

  Process() {
    if (this.m_elementsList.IsDirty()) {
      // (C++ invalidates the topper cache here)
      this.ReloadElementsList();
    }

    // (C++ refreshes the list's resources, then builds the topper cache once the image has been drawn: the browser
    // loads the list in Init and has no cache)
  }

  Draw(drawList: DrawList) {
    if (!this.IsVisible()) return;

    // (C++ refreshes the list's resources here, and draws the topper cache when it has one)
    if (!this.m_elementsList.IsLoaded()) return;

    this.m_elementsList.TryGet(TopperBackgroundImageId, ImageElement)?.Draw(drawList);
  }

  RefreshAnimations() {}

  /** The size its elements cover, from the view's origin: what the topper screen shows (in C++ the integration's
   * viewport has it).
   * @browserOnly */
  GetContentSize() {
    let w = 0;
    let h = 0;
    for (const element of this.m_elementsList.GetElements()) {
      if (element.GetHidden()) continue;
      const bounds = element.GetBounds();
      w = Math.max(w, bounds.x + bounds.w);
      h = Math.max(h, bounds.y + bounds.h);
    }
    return { w, h };
  }

  private OnElementsListLoaded() {
    this.SetVisible(true);
  }
}
