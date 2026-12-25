import { useId } from 'react';
import type { CSSProperties, ReactNode } from 'react';

import type { Profile } from './api';
import type { AccessoryKind } from './figure/accessories';
import { ACCESSORY_NAMES, COLOURS, TONES } from './look';

type Change = (change: Partial<Profile>) => void;

/** One choice of several. Real radio buttons, so arrow keys and screen readers work. */
function Choices<T extends string>({
  legend,
  className,
  options,
  value,
  onChange,
}: {
  legend: string;
  className: string;
  options: { value: T; label: string; show?: ReactNode; style?: CSSProperties }[];
  value: T;
  onChange: (value: T) => void;
}) {
  const name = useId();
  return (
    <fieldset className={`choices ${className}`}>
      <legend>{legend}</legend>
      {options.map((option) => (
        <label key={option.value} style={option.style} title={option.label}>
          <input
            type="radio"
            name={name}
            checked={option.value === value}
            onChange={() => onChange(option.value)}
            aria-label={option.label}
          />
          {option.show ?? option.label}
        </label>
      ))}
    </fieldset>
  );
}

export function LookFields({ profile, onChange }: { profile: Profile; onChange: Change }) {
  return (
    <>
      <Choices
        legend="Färg"
        className="colours"
        options={COLOURS.map(([value, label]) => ({ value: value as string, label, show: '', style: { background: value } }))}
        value={profile.accent}
        onChange={(accent) => onChange({ accent })}
      />
      <Choices
        legend="Förklädnad"
        className="chips"
        options={(Object.keys(ACCESSORY_NAMES) as AccessoryKind[]).map((value) => ({ value, label: ACCESSORY_NAMES[value] }))}
        value={profile.accessory}
        onChange={(accessory) => onChange({ accessory })}
      />
    </>
  );
}

export function ToneFields({ profile, onChange }: { profile: Profile; onChange: Change }) {
  return (
    <Choices
      legend="Ton"
      className="tones"
      options={(Object.keys(TONES) as Profile['tone'][]).map((value) => ({
        value,
        label: TONES[value].name,
        show: (
          <span>
            <strong>{TONES[value].name}</strong>
            <small>”{TONES[value].sample}”</small>
          </span>
        ),
      }))}
      value={profile.tone}
      onChange={(tone) => onChange({ tone })}
    />
  );
}
