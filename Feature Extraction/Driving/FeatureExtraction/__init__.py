import sys
import os
from typing import Dict, List, Optional, Tuple, Callable
import numpy

from .. import Geometry


def Rectify(data):
	"""
	Rectifies data into two channels
	@param data:
	@return:
	"""
	positive = numpy.clip(data, 0, numpy.inf)
	negative = -1 * numpy.clip(data, -numpy.inf, 0)
	return numpy.nan_to_num(numpy.hstack([positive, negative]))


def Power(data, powers = [1, 2, 3]):
	"""
	Returns the data raised to a set of powers
	@param data:
	@param powers:
	@return:
	"""
	out = []
	for power in powers:
		out.append(data ** power)
	return numpy.hstack(out)


def Derivatives(data, derivatives = [1, 2, 3]):
	"""
	Returns a set of derivatives of the data
	@param data:
	@param derivatives:
	@return:
	"""
	out = []
	for derivative in derivatives:
		pad = numpy.zeros((derivative, data.shape[-1]))
		der = numpy.diff(data, n = derivative, axis = 0)
		out.append(numpy.r_[pad, der])
	return numpy.hstack(out)


def MakeEyetrackingFeatures(trace, powers: List[int] = [1, 2, 3], derivatives: List[int] = [1, 2, 3], polar: bool = True,
							rectify: bool = True, center: Tuple[int, int] = (512, 384),
							nTRs: Optional[int] = None, fps: int = 60, TRDuration: float = 2.0045, integrate: bool = True,
							downsampler: Optional[Callable[[numpy.ndarray, int], numpy.ndarray]] = None,
							names: bool = False) -> [numpy.ndarray, List[str]]:
	"""
	Get eyetracking power across derivatives and powers
	@param trace: 		[t x 2] eyetracking trace in x, y, should be framewise values
	@param powers:		powers to expand to
	@param derivatives:	derivatives of traces to include
	@param polar:		include polar versions of raw traces?
	@param rectify:		rectify features?
	@param center:		center of screen to subtrace away from the trace
	@param nTRs:		number of TRs to downsample to, if None will not downsample
	@param fps:			fps of video, required for downsampling via integration
	@param TRDuration:	duration of TR in seconds, required for downsampling vis integration
	@param integrate:	downsample by integrating across TRs? If false, will call downsampler
	@param downsampler:	function to use for downsampling if not integrating
	@param names:		return list of names for the features instead of the features themselves?
	@return:
	"""
	if names:
		out = []
		for p in powers:
			out.append('Eyetrace X ^ {} power'.format(p))
			out.append('Eyetrace Y ^ {} power'.format(p))
		for d in derivatives:
			out.append('Eyetrace X derivative {}'.format(d))
			out.append('Eyetrace Y derivative {}'.format(d))
		if polar:
			out.append('Eyetrace polar angle')
			out.append('Eyetrace polar radius')
		if rectify:
			temp = [f + ' positive' for f in out] + [f + ' negative' for f in out]
			return temp
		return out

	trace[:, 0] -= center[0]
	trace[:, 1] -= center[1]

	nFeatures = (len(powers) + len(derivatives)) * 2 # for each dimension
	if polar:
		nFeatures += 2

	features = [Power(trace, powers), Derivatives(trace, derivatives)]
	if polar:
		features.append(Geometry.cart2polar(trace))

	features = numpy.hstack(features)

	if rectify:
		features = Rectify(features)

	framesPerTR = int(fps * TRDuration)

	if (nTRs is not None):
		if (integrate):
			downsampled = numpy.zeros([nTRs, features.shape[1]])
			for TR in range(nTRs):
				start = TR * framesPerTR
				end = start + framesPerTR
				downsampled[TR, :] = numpy.sum(features[start:end, :], axis = 0)
		else:
			downsampled = downsampler(features, nTRs)
		return downsampled
	return features.mean(axis = 1)