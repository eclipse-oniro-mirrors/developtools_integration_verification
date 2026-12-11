import * as PageInfo from '../reload/PageInfo';

/**
 * Page2.ets —— D11「已访问页面热重载」/ D14「页面结构」的页面真源。
 * 标题与结构标记直接取自 reload/PageInfo.ets，面板读同一份常量。
 */
@Entry
@Component
struct Page2 {
  build() {
    Column({ space: 8 }) {
      Text('Page2 标题：' + PageInfo.PAGE2_TITLE)
        .fontSize(18)
        .id('page2_title')
      Text('页面结构：' + PageInfo.PAGE2_STRUCT)
        .fontSize(12)
        .fontColor(Color.Gray)
        .id('page2_struct')
      if (PageInfo.PAGE2_STRUCT !== '单 @Component') {
        Text('第二个 @Component 已随结构变更渲染出来')
          .fontSize(12)
          .fontColor(Color.Gray)
          .id('page2_struct_extra')
      }
      Button('返回')
        .fontSize(12)
        .height(28)
        .id('page2_back')
        .onClick(() => {
          this.getUIContext().getRouter().back();
        })
    }
    .width('100%')
    .height('100%')
    .padding(12)
  }
}
