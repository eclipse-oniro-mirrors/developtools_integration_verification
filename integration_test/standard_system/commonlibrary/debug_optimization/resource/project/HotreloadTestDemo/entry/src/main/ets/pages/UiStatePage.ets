import { HotreloadScenarios } from '../reload/HotreloadScenarios';
import {
  D01Card, D02Card, D03Card, D04Card, D05Card,
  D06Card, D07Card, D08Card, D09Card, D10Card
} from '../reload/UiProbe';

/**
 * UiStatePage.ets —— 维度 D 页（标题取自 HotreloadScenarios.moduleTitleOf）
 *
 * 首页（Index）只按维度分类，这里是该维度下的全部测试点，保持原来的行 UI：
 *   按钮标题 = <编号> <测试点名称>（如 A01 基本函数体修改）
 *   灰字     = 修改内容（如 return 1 → return 2）
 *   结果文本 = <编号>: <语义值>（初始「未执行（点击按钮求值）」）
 *
 * 关键约定：初始状态不调用任何被测函数；点击按钮的瞬间才真正执行函数并显示结果，
 * 所以“点了才出值”的文本一定来自当前已加载的代码——热重载生效就变成 v2 语义值，
 * 没生效就仍是 v1，不会被渲染期缓存骗过。
 */
@Entry
@Component
struct UiStatePage {
  @State values: string[] = [];
  private ids: string[] = HotreloadScenarios.idsOf('D');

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

  /** 逐行触发一次求值（等价于把本维度每个按钮都点一遍，用于快速扫全表） */
  private refreshAll(): void {
    const next: string[] = [];
    for (let i = 0; i < this.ids.length; i++) {
      next.push(HotreloadScenarios.safeRowText(this.ids[i]));
    }
    this.values = next;
  }

  build() {
    Column({ space: 4 }) {
      Text(HotreloadScenarios.moduleTitleOf('D'))
        .fontSize(20)
        .fontWeight(FontWeight.Bold)
        .margin({ top: 8 })
        .id('page_ui')
      Text('共 ' + this.ids.length + ' 个测试点：点按钮才执行函数取值，热重载后应变为补丁后的语义值')
        .fontSize(12)
        .fontColor(Color.Gray)
      Row({ space: 8 }) {
        Button('全部重新求值')
          .fontSize(12)
          .height(28)
          .id('refresh_all')
          .onClick(() => {
            this.refreshAll();
          })
        Button('返回首页')
          .fontSize(12)
          .height(28)
          .id('back_home')
          .onClick(() => {
            this.getUIContext().getRouter().back();
          })
        Button('打开 Page2')
          .fontSize(12)
          .height(28)
          .id('probe_open_page2')
          .onClick(() => {
            this.getUIContext().getRouter().pushUrl({ url: 'pages/Page2' });
          })
        Button('打开 Page3')
          .fontSize(12)
          .height(28)
          .id('probe_open_page3')
          .onClick(() => {
            this.getUIContext().getRouter().pushUrl({ url: 'pages/Page3' });
          })
      }
      .margin({ bottom: 4 })

      Scroll() {
        Column({ space: 6 }) {
          ForEach(this.ids, (id: string, index: number) => {
            Column({ space: 2 }) {
              Row({ space: 6 }) {
                Button(HotreloadScenarios.titleOf(id))
                  .fontSize(12)
                  .height(30)
                  .layoutWeight(1)
                  .id('row_' + id + '_btn')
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
                .id('row_' + id + '_val')
              if (id === 'D01') {
                D01Card()
              } else if (id === 'D02') {
                D02Card()
              } else if (id === 'D03') {
                D03Card()
              } else if (id === 'D04') {
                D04Card()
              } else if (id === 'D05') {
                D05Card()
              } else if (id === 'D06') {
                D06Card()
              } else if (id === 'D07') {
                D07Card()
              } else if (id === 'D08') {
                D08Card()
              } else if (id === 'D09') {
                D09Card()
              } else if (id === 'D10') {
                D10Card()
              }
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
