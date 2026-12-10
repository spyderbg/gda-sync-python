// Egt::Game::AlphaFamily::ExitGameSwButtonView (BurningCrownTetraSpins10View/SwButtons/ExitGameSwButtonView.h/.cpp): the
// home button, which requests the exit (ExitGameView presents it). In the Tetra theme the button stays drawn while the
// state hides its view, though disabled, as the Tetra match does not exit.

import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import type { DrawList } from '@game/engine/GameVideoCtrl/DrawList';
import { ButtonElement } from '@game/engine/GameVideoCtrl/ViewElements/ButtonElement';
import * as tweeny from '@game/hat_libs/tweeny/tweeny';
import { IExitGameSwButtonView, IExitGameSwButtonViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/SwButtonViews.bridge';
import { ThemeType } from '@game/alpha_family/libs/AlphaFamily/Views/BaseInterfaces/IThemeView';
import { ButtonView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/Components/ButtonView';
import { ThemeLayout } from '../ThemeLayout';

const ExitGameSwButtonViewId = 'ExitGameSwButtonView';
const ButtonExitGameId = 'button_exit_game';

export class ExitGameSwButtonView extends ButtonView<IExitGameSwButtonViewEvents> {
  private readonly m_themeLayout = new ThemeLayout(this.m_elementsList, tweeny.ref(this, 'm_theme'));

  constructor() {
    super(ExitGameSwButtonViewId, IExitGameSwButtonView, new IExitGameSwButtonViewEvents());
  }

  Init(runtime: Runtime) {
    super.Init(runtime);
    this.InitElementsList(ExitGameSwButtonViewId);
    return true;
  }

  Deinit() {
    this.DeinitElementsList();
    super.Deinit();
  }

  ReloadElementsList() {
    if (this.IsVisible() || this.m_theme !== ThemeType.Tetra) {
      super.ReloadElementsList();
      return;
    }

    this.DeinitElementsList();
    this.InitElementsList(ExitGameSwButtonViewId);
    // (C++ loads the list here: the browser's InitElementsList loads it)
  }

  Draw(drawList: DrawList) {
    if (this.m_theme !== ThemeType.Tetra) {
      super.Draw(drawList);
      return;
    }

    // (C++ refreshes the list's resources here, which loads it: the browser's elements list loads in Init)
    if (!this.m_elementsList.IsLoaded()) return;

    const button = this.m_elementsList.Get(this.m_themeLayout.ElementId(ButtonExitGameId), ButtonElement);
    button.SetHidden(false);
    button.SetEnabled(false);
    this.m_elementsList.Draw(drawList);
  }

  protected OnThemeChanged() {
    this.m_themeLayout.Apply();
    this.SetButtonId(this.m_themeLayout.ElementId(ButtonExitGameId));
  }
}
