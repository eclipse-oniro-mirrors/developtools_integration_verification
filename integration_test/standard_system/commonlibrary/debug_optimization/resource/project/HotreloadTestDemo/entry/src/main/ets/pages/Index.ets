import { HotreloadScenarios } from '../reload/HotreloadScenarios';

/**
 * Index.ets
 *
 * 热重载验证面板：一行一个测试点。
 *   按钮标题 = <编号> <测试点名称>（如 A01 基本函数体修改）
 *   灰色小字 = 修改内容（如 return 1 → return 2）
 *   结果文本 = <编号>: <语义值>（如 A01: f01()=1）
 *
 * 关键约定：初始状态不调用任何被测函数，只显示「未执行（点击按钮求值）」；
 * 点击按钮的瞬间才真正执行函数并显示结果，因此“点了才出值”的文本一定来自
 * 当前已加载的代码——热重载生效就变成 v2 语义值（A02: f02(3)=6），
 * 没生效就仍是 v1（A02: f02(3)=3），不会被渲染期缓存骗过。
 */
@Entry
@Component
struct Index {
  @State values: string[] = [];
  private ids: string[] = HotreloadScenarios.ids();

  aboutToAppear(): void {
    const init: string[] = [];
    for (let i = 0; i < this.ids.length; i++) {
      init.push(HotreloadScenarios.pendingText(this.ids[i]));
    }
    this.values = init;
  }

  private refreshRow(index: number, id: string): void {
    const next: string[] = this.values.slice();
    next[index] = HotreloadScenarios.safeRowText(id);
    this.values = next;
  }

  /** 逐行触发一次求值（等价于把每个按钮都点一遍，用于快速扫全表） */
  private refreshAll(): void {
    const next: string[] = [];
    for (let i = 0; i < this.ids.length; i++) {
      next.push(HotreloadScenarios.safeRowText(this.ids[i]));
    }
    this.values = next;
  }

  build() {
    Column({ space: 4 }) {
      Text('HotreloadTestDemo')
        .fontSize(20)
        .fontWeight(FontWeight.Bold)
        .margin({ top: 8 })
      Text('结果默认不显示：点按钮才执行函数取值，热重载后应变为补丁后的语义值')
        .fontSize(12)
        .fontColor(Color.Gray)
      Button('全部重新求值')
        .fontSize(12)
        .height(28)
        .margin({ bottom: 4 })
        .onClick(() => {
          this.refreshAll();
        })

      Scroll() {
        Column({ space: 6 }) {
          ForEach(this.ids, (id: string, index: number) => {
            Column({ space: 2 }) {
              Row({ space: 6 }) {
                Button(HotreloadScenarios.titleOf(id))
                  .fontSize(12)
                  .height(30)
                  .layoutWeight(1)
                  .onClick(() => {
                    this.refreshRow(index, id);
                  })
                if (HotreloadScenarios.isColorRow(id)) {
                  Row()
                    .width(24)
                    .height(24)
                    .backgroundColor(HotreloadScenarios.colorOf())
                }
              }
              .width('100%')

              Text('修改内容：' + HotreloadScenarios.changeOf(id))
                .fontSize(10)
                .fontColor(Color.Gray)
                .width('100%')
                .padding({ left: 6 })
              Text(this.values[index])
                .fontSize(13)
                .fontWeight(FontWeight.Medium)
                .width('100%')
                .padding({ left: 6 })
            }
            .width('100%')
            .padding({ top: 4, bottom: 4 })
            .border({ width: { bottom: 1 }, color: '#1A1B1C1A' })
          }, (id: string) => id)
        }
        .width('100%')
      }
      .layoutWeight(1)
      .width('100%')
    }
    .width('100%')
    .height('100%')
    .padding(8)
  }
}
