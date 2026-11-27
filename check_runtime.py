"""Run the original regression and the guided-tour runtime check."""

import check_project
from guide.check import main as guide_main


def main():
    regression = check_project.main()
    guided = guide_main()
    return 0 if regression == 0 and guided == 0 else 1


if __name__ == '__main__':
    raise SystemExit(main())
