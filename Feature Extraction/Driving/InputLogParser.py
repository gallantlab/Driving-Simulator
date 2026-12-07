# A re-written parser for the legacy input logs created from pygame
from xml.etree.ElementTree import Element, tostring
from xml.dom import minidom
from lxml import etree
import numpy
from scipy import stats, signal

class LogParser:
	"""
	Parses logs produced by InputLogger
	"""
	def __init__(self, fileName):
		"""

		@param fileName:	name of log file
		"""

		with open(fileName, 'r') as logFile:
			self.log = etree.parse(logFile.read()).getroot()

		self.pollrate = int(self.log.find('Static-Entities)').find('poll-rate').text)

	def getIntegratedInputs(self, chunkate = False, discard = True):
		"""
		Gets inputs integrated by TR
		@param chunkate:	bool, are there multiple runs in here? if so return a list
		@param discard: 	bool, discard "runs" have have small numbers of TRs?
		@return:
		"""
		integratedLog = self.log['Integrated-Inputs']
		nTRs = int(integratedLog['@numTRs'])
		inputs = numpy.zeros([nTRs, 22])		# num TRs by 20 input actions
		for TR in integratedLog['TR']:
			TRnumber = int(TR['@number'])
			inputs[TRnumber, 0] = float(TR[self.controls.moveForward])
			inputs[TRnumber, 1] = float(TR[self.controls.moveBackward])
			inputs[TRnumber, 2] = float(TR[self.controls.moveLeft])
			inputs[TRnumber, 3] = float(TR[self.controls.moveRight])
			inputs[TRnumber, 4] = float(TR[self.controls.lookUp])
			inputs[TRnumber, 5] = float(TR[self.controls.lookDown])
			inputs[TRnumber, 6] = float(TR[self.controls.lookLeft])
			inputs[TRnumber, 7] = float(TR[self.controls.lookRight])
			inputs[TRnumber, 8] = float(TR[self.controls.leftTrigger]['Trigger-down'])
			inputs[TRnumber, 9] = float(TR[self.controls.leftTrigger]['Trigger-up'])
			inputs[TRnumber, 10] = float(TR[self.controls.rightTrigger]['Trigger-down'])
			inputs[TRnumber, 11] = float(TR[self.controls.rightTrigger]['Trigger-up'])
			inputs[TRnumber, 12] = int(TR[self.controls.A])
			inputs[TRnumber, 13] = int(TR[self.controls.B])
			inputs[TRnumber, 14] = int(TR[self.controls.X])
			inputs[TRnumber, 15] = int(TR[self.controls.Y])
			inputs[TRnumber, 16] = int(TR[self.controls.DpadUp])
			inputs[TRnumber, 17] = int(TR[self.controls.DpadDown])
			inputs[TRnumber, 18] = int(TR[self.controls.DpadLeft])
			inputs[TRnumber, 19] = int(TR[self.controls.DpadRight])
			inputs[TRnumber, 20] = int(TR[self.controls.backButton])
			inputs[TRnumber, 21] = int(TR[self.controls.startButton])

		if chunkate:
			nRuns = self.getNumRuns() - 1
			listInputs = []
			TRlengths = self.getTicksBetweenTRs()
			startTRs = numpy.argpartition(TRlengths, -nRuns)[-nRuns:]
			startTRs.sort()
			startTRs += 1
			startTRs = numpy.insert(startTRs, 0, 0)
			for i in range(nRuns + 1):
				start = startTRs[i]
				if i == nRuns:
					end = inputs.shape[0]
				else:
					end = startTRs[i + 1]
				listInputs.append(inputs[start:end, :])
			inputs = listInputs

			if discard:
				meanLength = 0
				for run in inputs:
					meanLength += run.shape[0]
				meanLength /= len(inputs)
				runsToDiscard = []
				for i in range(len(inputs)):
					if inputs[i].shape[0] < meanLength / 2:
						runsToDiscard.append(i)
				if len(runsToDiscard) > 0:
					out = []
					for i in range(len(inputs)):
						if i not in runsToDiscard:
							out.append(inputs[i])
					inputs = out

		return inputs

	@property
	def integratedInputNames(self):
		return [self.controls.moveForward,
				self.controls.moveBackward,
				self.controls.moveLeft,
				self.controls.moveRight,
				self.controls.lookUp,
				self.controls.lookDown,
				self.controls.lookLeft,
				self.controls.lookRight,
				self.controls.leftTrigger + ' down',
				self.controls.leftTrigger + ' up',
				self.controls.rightTrigger + ' down',
				self.controls.rightTrigger + ' up',
				self.controls.A,
				self.controls.B,
				self.controls.X,
				self.controls.Y,
				self.controls.DpadUp,
				self.controls.DpadDown,
				self.controls.DpadLeft,
				self.controls.DpadRight,
				self.controls.backButton,
				self.controls.startButton]

	def getRawInputs(self, resample = False, chunkate = True):
		"""
		Gets raw inputs

		@param resample:		bool, resample such that there are an equal number of ticks between TRs?
		@param chunkate:		bool, are there multiple runs in here? if so return a list
		@return:
		"""
		# TR ticks
		integratedLog = self.log['Integrated-Inputs']
		nTRs = int(integratedLog['@numTRs'])
		TRtick = numpy.zeros([nTRs])

		TRdiffs = self.getTicksBetweenTRs()
		TRduration = stats.mode(TRdiffs).mode[0]	# mode number of ticks between TRs

		for TR in integratedLog['TR']:
			TRtick[int(TR['@number'])] = int(TR['@tick'])
		TRtick = TRtick.astype(int).tolist()
		nTicks = TRtick[-1] - TRtick[0] + 1 + TRduration
		allTicks = self.log['Raw-Inputs']['Tick']
		inputs = numpy.zeros([nTicks, 16])		# 15 input dimensions plus an indicator of TR

		dataStart = TRtick[0] - TRduration # because TTL comes at end of TR
		for tick in allTicks:
			tickNumber = int(tick['@number'])
			# we only get stuff starting at the first TR
			if tickNumber >= dataStart and tickNumber <= TRtick[-1]:
				n = tickNumber - dataStart
				inputs[n, 0] = float(tick['Left-Vertical'])
				inputs[n, 1] = float(tick['Left-Horizontal'])
				inputs[n, 2] = float(tick['Right-Vertical'])
				inputs[n, 3] = float(tick['Right-Horizontal'])
				inputs[n, 4] = float(tick['Left-Trigger'])
				inputs[n, 5] = float(tick['Right-Trigger'])
				inputs[n, 6] = float(tick['A'])
				inputs[n, 7] = float(tick['B'])
				inputs[n, 8] = float(tick['X'])
				inputs[n, 9] = float(tick['Y'])
				inputs[n, 10] = float(tick['Back'])
				inputs[n, 11] = float(tick['Start'])
				inputs[n, 12] = float(tick['Xbox'])
				dpad = tick['dpad'].split()
				inputs[n, 13] = int(dpad[0])	# dpad LR
				inputs[n, 14] = int(dpad[1])	# dpad UD
				if tickNumber in TRtick:
					inputs[n, 15] = 1


		if chunkate:

			# because of TTL recording reasons
			numTRs = [a.shape[0] for a in self.getIntegratedInputs()]

			nRuns = self.getNumRuns() - 1
			listInputs = []
			TRlengths = self.getTicksBetweenTRs()
			startTRs = numpy.argpartition(TRlengths, -nRuns)[-nRuns:]
			startTRs.sort()
			startTRs += 1
			startTRs = numpy.insert(startTRs, 0, 0)
			for i in range(nRuns + 1):
				print("chunking run {}".format(i))
				start = TRtick[startTRs[i]] - TRtick[0]
				if i == nRuns:
					end = TRtick[-1] - TRtick[0]
				else:
					end = TRtick[startTRs[i + 1]] - TRtick[0]

				# correct for missing TTLS
				expectedDuration = numTRs[i] * TRduration
				if (end - start < expectedDuration):
					end = start + expectedDuration

				thisRun = inputs[start:end, :]
				# but because this start-end include the inter-run period with no TRs
				# we clip the end at the last TTL
				lastTTL = int(numpy.where(thisRun[:, 15] > 0)[0][-1] + 1)
				thisRun = thisRun[:lastTTL, :]
				listInputs.append(thisRun)

			if resample:
				resampled = []
				for run in range(nRuns + 1):
					nTRsInRun = numpy.sum(listInputs[run][:, 15])
					print("resampling run {} with {} TRs".format(run, nTRsInRun))
					nSamplesInRun = nTRsInRun * TRduration
					resampledRun = signal.resample(listInputs[run], nSamplesInRun)
					resampledRun[:, 6:] = resampledRun[:, 6:].astype(int)
					resampled.append(resampledRun)
				listInputs = resampled

			inputs = listInputs


		elif resample:
			resampled = []
			for TR in range(nTRs - 1):
				startIndex = TRtick[TR] - TRtick[0]
				endIndex = TRtick[TR + 1] - TRtick[0]
				resampled.append(signal.resample(inputs[startIndex:endIndex, :], TRduration))
			inputs = numpy.vstack(tuple(resampled))
			inputs[:, 6:] = inputs[:, 6:].astype(int)

		return inputs
	def getTRticks(self):
		"""
		Gets the tick numbers for the TRs
		@return:
		"""
		integratedLog = self.log['Integrated-Inputs']
		nTRs = int(integratedLog['@numTRs'])
		TRtick = numpy.zeros([nTRs], dtype = int)
		for TR in integratedLog['TR']:
			TRtick[int(TR['@number'])] = int(TR['@tick'])
		return TRtick

	def getTicksBetweenTRs(self):
		"""
		Gets the number of ticks between each TR
		@return:
		"""
		return numpy.diff(self.getTRticks())

	def getNumRuns(self):
		"""
		Gets the number of runs contained in this file by looking at discontinuities
		@return:
		"""
		diffs = self.getTicksBetweenTRs()
		mode = stats.mode(diffs).mode[0]
		return numpy.sum(diffs > 2 * mode) + 1	# assumes anything longer than 2 TRs is a discontinuity
