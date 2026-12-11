/**
 * SpecProbe.ets —— 「官网规格」维度里 N08（@Builder / @State 修改）的被测组件。
 * 只在 SpecPage 里渲染：@Builder 渲染 @State 内容，aboutToAppear 把渲染态写进 ProbeStore。
 */
import { ProbeStore } from './ProbeStore';

@Component
export struct SpecProbe {
  @State specContent: string = '默认'; // N08

  aboutToAppear(): void {
    ProbeStore.set('N08', '@Builder/@State 内容="' + this.specContent + '"');
  }

  @Builder
  specBuilder() {
    Text(this.specContent).id('probe_n08')
  }

  build() {
    Column({ space: 4 }) {
      this.specBuilder()
    }
    .width('100%')
    .padding(6)
    .border({ width: 1, color: '#1A1B1C1A' })
  }
}
