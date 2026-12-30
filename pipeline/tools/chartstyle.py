"""One look for every figure: white surface, one data colour, dark ink for text and thresholds."""
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                            # noqa: E402

BLUE, ORANGE, AQUA = '#257de0', '#f47230', '#00b894'      # first three slots: colour-blind safe as a set
FILL, INK, MUTED, GRID, OUT = '#cce3fd', '#191919', '#666666', '#e6e6e6', '#efefef'

plt.rcParams.update({
    'font.size': 9, 'axes.titlesize': 10, 'axes.titleweight': 'bold', 'axes.titlelocation': 'left',
    'axes.edgecolor': '#bbbbbb', 'axes.labelcolor': MUTED, 'text.color': INK, 'xtick.color': MUTED,
    'ytick.color': MUTED, 'axes.spines.top': False, 'axes.spines.right': False, 'axes.grid': True,
    'grid.color': GRID, 'grid.linewidth': 0.6, 'axes.axisbelow': True, 'legend.frameon': False,
    'figure.dpi': 110, 'savefig.dpi': 160, 'savefig.facecolor': 'white'})


def save(fig, base):
    fig.savefig(base + '.png', bbox_inches='tight')
    fig.savefig(base + '.pdf', bbox_inches='tight')
    plt.close(fig)
