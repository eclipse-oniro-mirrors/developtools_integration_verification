import { HotreloadScenarios } from '../reload/HotreloadScenarios';

/**
 * Index.ets —— 热重载验证面板首页
 *
 * 与 DebugTestDemo 对齐：首页只按维度分类，一行一个维度，点按钮进入维度页；
 * 具体测试点在二级维度页（BasicPage / ClassPage / UiStatePage / SpecPage）里，
 * 仍然是“一个测试点三行”的原 UI：
 *   按钮标题 = <编号> <测试点名称>
 *   灰字     = 修改内容
 *   结果文本 = <编号>: <语义值>（初始「未执行（点击按钮求值）」）
 */
@Entry
@Component
struct Index {
  private keys: string[] = HotreloadScenarios.moduleKeys();

  build() {
    Column({ space: 4 }) {
      Text('HotreloadTestDemo')
        .fontSize(24)
        .fontWeight(FontWeight.Bold)
        .margin({ top: 36, bottom: 4 })

      Text('docs/12 热重载场景：首页按维度分类，进入维度页后逐行点按钮求值')
        .fontSize(13)
        .fontColor(Color.Gray)
        .margin({ bottom: 8 })

      Scroll() {
        Column({ space: 4 }) {
          ForEach(this.keys, (key: string) => {
            Column({ space: 2 }) {
              Text(HotreloadScenarios.moduleTitleOf(key))
                .fontSize(18)
                .fontWeight(FontWeight.Medium)
                .width('100%')
              Text(HotreloadScenarios.moduleDescOf(key))
                .fontSize(11)
                .fontColor(Color.Gray)
                .width('100%')
                .margin({ bottom: 4 })
              Button('进入' + HotreloadScenarios.moduleTitleOf(key) + '（' +
                HotreloadScenarios.idsOf(key).length + ' 项）')
                .width('100%')
                .fontSize(13)
                .height(36)
                .id('nav_' + HotreloadScenarios.moduleSlugOf(key))
                .onClick(() => {
                  this.getUIContext().getRouter().pushUrl({
                    url: 'pages/' + HotreloadScenarios.modulePageOf(key)
                  });
                })
            }
            .width('100%')
            .padding({ top: 10, bottom: 10 })
          }, (key: string) => key)
        }
        .width('100%')
      }
      .layoutWeight(1)
    }
    .width('100%')
    .height('100%')
    .padding({ left: 12, right: 12 })
  }
}
