// Egt::Game::AlphaFamily::ExitGameSwButtonView (JokerReelsCoins10View/SwButtons/ExitGameSwButtonView.h/.cpp): the
// home button, which requests the exit (ExitGameView presents it).

import type { Runtime } from '@game/engine/GameCore/RuntimeAccess';
import { IExitGameSwButtonView, IExitGameSwButtonViewEvents } from '@game/alpha_family/libs/AlphaFamily/Views/SwButtonViews.bridge';
import { ButtonView } from '@game/alpha_family/libs/AlphaFamilyVideoCtrl/Components/ButtonView';

const ExitGameSwButtonViewId = 'ExitGameSwButtonView';
const ButtonExitGameId = 'button_exit_game';

export class ExitGameSwButtonView extends ButtonView<IExitGameSwButtonViewEvents> {
  constructor() {
    super(ExitGameSwButtonViewId, IExitGameSwButtonView, new IExitGameSwButtonViewEvents());
  }

  Init(runtime: Runtime) {
    super.Init(runtime);
    this.InitElementsList(ExitGameSwButtonViewId, () => this.SetButtonId(ButtonExitGameId));
    return true;
  }

  Deinit() {
    this.DeinitElementsList();
    super.Deinit();
  }
}
