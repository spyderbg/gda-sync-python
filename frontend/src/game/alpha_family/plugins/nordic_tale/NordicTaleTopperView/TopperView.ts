// Egt::Game::AlphaFamily::TopperView (NordicTaleTopperView/TopperView.h/.cpp): the topper screen's
// picture (TopperView.json's image_game_background). The C++ draws the image once into a texture of the topper's
// renderer and then draws that texture each frame (BuildTopperCache, BlitTopperCache); the browser has no topper
// renderer to draw into, so it draws the image each frame, as the C++ does until its cache is built.

import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import type { DrawList } from '@game/engine/GameVideoCtrl/DrawList';
import { type ITopperView, ITopperView as ITopperViewToken } from '@game/alpha_family/libs/AlphaFamily/Views/IOverlayViews.bridge';
import { BaseView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/BaseView';
import { ImageElement } from '@game/engine/GameVideoCtrl/ViewElements/ImageElement';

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
    this.DeinitElementsList();
    this.RuntimeRemove(ITopperViewToken);
  }

  Process() {
    if (this.m_elementsList.IsDirty()) {
      this.ReloadElementsList();
    }
  }

  Draw(drawList: DrawList) {
    if (!this.IsVisible()) return;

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
