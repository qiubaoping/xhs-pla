import { Component, type ErrorInfo, type ReactNode } from 'react';

interface Props {
  children: ReactNode;
}

interface State {
  error: Error | null;
}

/** 兜住渲染期异常，保证任何页面出错时都是可读提示而不是白屏。 */
export class ErrorBoundary extends Component<Props, State> {
  override state: State = { error: null };

  static getDerivedStateFromError(error: Error): State {
    return { error };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error('[xhs-pla] 渲染异常', error, info.componentStack);
  }

  private reset = (): void => {
    this.setState({ error: null });
  };

  override render(): ReactNode {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className="mx-auto max-w-xl rounded-xl border border-rose-500/40 bg-rose-500/5 p-6 text-sm text-rose-100">
        <h2 className="mb-2 text-base font-semibold">界面渲染出错</h2>
        <p className="mb-4 text-rose-200/80">{error.message}</p>
        <button
          type="button"
          onClick={this.reset}
          className="rounded-md border border-rose-400/50 px-3 py-1.5 text-xs font-medium hover:bg-rose-500/10"
        >
          重试
        </button>
      </div>
    );
  }
}
