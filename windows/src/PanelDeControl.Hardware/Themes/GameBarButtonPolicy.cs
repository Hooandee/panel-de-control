namespace PanelDeControl.Hardware.Themes;

public enum GameBarAction
{
    None,
    Game,
    SteamMenu,
}

/// <summary>Opening Game Bar alone never invokes Steam. A quick close consumes the original target once.</summary>
public sealed class GameBarButtonPolicy
{
    public const string OverGame = "game";
    public static readonly TimeSpan DoublePress = TimeSpan.FromMilliseconds(1000);

    private readonly object gate = new();
    private GameBarAction pending;

    public void Shown(string hostAnswer)
    {
        lock (gate)
        {
            pending = hostAnswer switch
            {
                OverGame => GameBarAction.Game,
                "steam_menu" => GameBarAction.SteamMenu,
                _ => GameBarAction.None,
            };
        }
    }

    /// <summary>The widget's Home button closed Game Bar: that closing is not a second press.</summary>
    public void Forget()
    {
        lock (gate)
        {
            pending = GameBarAction.None;
        }
    }

    public GameBarAction Hidden(TimeSpan shownFor, bool gameRunning)
    {
        lock (gate)
        {
            var action = pending;
            pending = GameBarAction.None;
            if (shownFor >= DoublePress || (action == GameBarAction.Game && !gameRunning))
            {
                return GameBarAction.None;
            }

            return action;
        }
    }
}
