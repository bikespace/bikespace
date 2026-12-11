import React, {useEffect, useCallback} from 'react';

import {ParkingDuration} from '@/interfaces/Submission';

import {trackUmamiEvent} from '@/utils';

import {useStore} from '@/states/store';

import {SidebarButton} from '@/components/shared-ui/sidebar-button';
import {
  SidebarDetailsDisclosure,
  SidebarDetailsContent,
} from '@/components/shared-ui/sidebar-details-disclosure';

import {parkingDurationLabels} from '../filter-labels';
import styles from './filter-parking-duration.module.scss';

export function FilterParkingDuration() {
  const {parkingDuration, setFilters} = useStore(state => ({
    parkingDuration: state.filters.parkingDuration,
    setFilters: state.setFilters,
  }));

  useEffect(() => {
    if (parkingDuration.length === 0) return;

    trackUmamiEvent(
      'parkingdurationfilter',
      Object.values(ParkingDuration).reduce(
        (acc, next) => ({
          ...acc,
          [next]: parkingDuration.includes(next),
        }),
        {}
      )
    );
  }, [parkingDuration]);

  const handleChange = useCallback(
    (value: ParkingDuration) => {
      setFilters({
        parkingDuration: parkingDuration?.includes(value)
          ? parkingDuration.filter(v => v !== value)
          : [...(parkingDuration || []), value],
      });
    },
    [parkingDuration]
  );

  return (
    <SidebarDetailsDisclosure open>
      <summary>Parking Duration</summary>
      <SidebarDetailsContent>
        <div className={styles.categoryButtons}>
          {durationButtons.map(({label, durations}) => (
            <SidebarButton
              key={label}
              onClick={() => setFilters({parkingDuration: durations})}
            >
              {label}
            </SidebarButton>
          ))}
        </div>
        <div className={styles.durationCheckboxes}>
          {(Object.keys(parkingDurationLabels) as ParkingDuration[]).map(
            value => (
              <div key={value} className={styles.durationCheckbox}>
                <input
                  type="checkbox"
                  id={`filter-parking-duration-${value}`}
                  name={value}
                  className="filter-parking-duration-input"
                  checked={parkingDuration?.includes(value)}
                  onChange={() => {
                    handleChange(value);
                  }}
                />
                <label htmlFor={`filter-parking-duration-${value}`}>
                  {parkingDurationLabels[value]}
                </label>
              </div>
            )
          )}
        </div>
      </SidebarDetailsContent>
    </SidebarDetailsDisclosure>
  );
}

const durationButtons = [
  {
    label: 'Short-Term',
    durations: [ParkingDuration.Minutes, ParkingDuration.Hours],
  },
  {
    label: 'Long-Term',
    durations: [ParkingDuration.Overnight, ParkingDuration.MultiDay],
  },
];
