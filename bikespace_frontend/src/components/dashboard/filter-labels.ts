import {IssueType, ParkingDuration} from '@/interfaces/Submission';

export const issueLabels = {
  [IssueType.NotProvided]: 'No nearby parking',
  [IssueType.Damaged]: 'Parking damaged',
  [IssueType.Full]: 'Parking full',
  [IssueType.Abandoned]: 'Abandoned bicycle',
  [IssueType.Other]: 'Other issue',
};

export const parkingDurationLabels = {
  [ParkingDuration.Minutes]: 'less than an hour',
  [ParkingDuration.Hours]: 'several hours',
  [ParkingDuration.Overnight]: 'overnight',
  [ParkingDuration.MultiDay]: 'several days',
};
