using System;
using Windows.Foundation;
using Windows.UI.Xaml;
using Windows.UI.Xaml.Controls;

namespace PanelDeControl.GameBar;

/// <summary>Vertical stack that spaces only its visible children: UWP's StackPanel also adds Spacing around collapsed ones.</summary>
public sealed class VisibleStackPanel : Panel
{
    public double Spacing { get; set; }

    protected override Size MeasureOverride(Size availableSize)
    {
        var width = 0.0;
        var height = 0.0;
        var first = true;
        foreach (var child in Children)
        {
            child.Measure(new Size(availableSize.Width, double.PositiveInfinity));
            if (child.Visibility != Visibility.Visible)
            {
                continue;
            }

            height += (first ? 0 : Spacing) + child.DesiredSize.Height;
            width = Math.Max(width, child.DesiredSize.Width);
            first = false;
        }

        return new Size(width, height);
    }

    protected override Size ArrangeOverride(Size finalSize)
    {
        var top = 0.0;
        var first = true;
        foreach (var child in Children)
        {
            if (child.Visibility != Visibility.Visible)
            {
                child.Arrange(new Rect(0, top, 0, 0));
                continue;
            }

            top += first ? 0 : Spacing;
            child.Arrange(new Rect(0, top, finalSize.Width, child.DesiredSize.Height));
            top += child.DesiredSize.Height;
            first = false;
        }

        return new Size(finalSize.Width, top);
    }
}
