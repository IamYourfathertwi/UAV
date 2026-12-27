##計算區域的長寬、中心點座標等資訊
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)#dataclass 會自動幫你產生初始化函式，省去自己寫下面這段。
class Area:

    # 座標順序為 (east, north)，單位為公尺
    top_left: tuple
    bottom_right: tuple

    def __post_init__(self):#檢查輸入座標是不是左上右下

        left, top = self.top_left
        right, bottom = self.bottom_right

        # 檢查座標是否為有限數值
        if not all(isfinite(v) for v in (left, top, right, bottom)):
            raise ValueError("座標必須是有限數值")

        # 檢查區域方向及長寬
        if left >= right or top <= bottom:
            raise ValueError("左上角必須在右下角的左方且上方")

    @property
    def width(self):#取得寬度
        return self.bottom_right[0] - self.top_left[0]

    @property
    def height(self):#取得高度
        return self.top_left[1] - self.bottom_right[1]

    @property
    def center(self):#取得中心點座標

        left, top = self.top_left

        return (left + self.width / 2, top - self.height / 2)

    @property
    def corners(self):#取得四個角座標，順時針排列 -> [0 1 2 3] [左上、右上、右下、左下]

        left, top = self.top_left
        right, bottom = self.bottom_right

        # 從左上角開始順時針排列
        return (
            self.top_left,
            (right, top),
            self.bottom_right,
            (left, bottom)
        )

if __name__ == "__main__":

    area = Area((0, 100), (100, 0))

    print("左上角:", area.top_left)
    print("右下角:", area.bottom_right)
    print("寬度:", area.width)
    print("長度:", area.height)
    print("中心點:", area.center)