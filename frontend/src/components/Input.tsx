import type { InputHTMLAttributes } from 'react';

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  /** What to say when the value is not valid. The browser would say it in its own language. */
  needs: string;
}

export default function Input({ needs, ...rest }: Props) {
  return (
    <input
      {...rest}
      onInvalid={(event) => event.currentTarget.setCustomValidity(needs)}
      onInput={(event) => event.currentTarget.setCustomValidity('')}
      className="field"
    />
  );
}
