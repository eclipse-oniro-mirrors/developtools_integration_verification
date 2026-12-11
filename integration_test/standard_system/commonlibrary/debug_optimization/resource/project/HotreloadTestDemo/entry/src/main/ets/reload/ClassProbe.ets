/**
 * ClassProbe.ets —— 「类修改」维度里 C05（@Builder 方法修改）的被测组件。
 * 只在 ClassPage 里渲染：@Builder 真的把 builderContent 渲染成文本，
 * aboutToAppear 把自己当前的渲染态写进 ProbeStore，面板行 C05 读的正是这份快照。
 */
import { ProbeStore } from './ProbeStore';

@Component
export struct ClassProbe {
  @State builderContent: string = 'v1'; // C05

  aboutToAppear(): void {
    ProbeStore.set('C05', 'buildContent: "' + this.builderContent + '"');
  }

  @Builder
  buildContent() {
    Text(this.builderContent).id('probe_c05')
  }

  build() {
    Column({ space: 4 }) {
      this.buildContent()
    }
    .width('100%')
    .padding(6)
    .border({ width: 1, color: '#1A1B1C1A' })
  }
}
