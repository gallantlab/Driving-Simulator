from __future__ import print_function
from xml.etree.ElementTree import Element, tostring
from xml.dom import minidom
from lxml import etree
import numpy
from shapely.geometry import Point, Polygon
from typing import List

from . import Geometry
from .SemanticCategories import DisplayedPromptType
GeneratePolarBinPoints = Geometry.GeneratePolarBinPoints

TWO_PI = 2 * numpy.pi

def prettyXML(element):
	"""
	Tabbed toString() of the XML tree
	@param element:
	@return:
	"""
	rough = tostring(element, 'utf-8')
	reparsed = minidom.parseString(rough)
	return reparsed.toprettyxml()

class FramePosition:
	"""
	Struct used to record the position and rotation of an entity.
	Each tick is a frame in the output file
	"""

	def __init__(self, frame, position, rotation):
		"""
		Constructor
		@param frame:		int, frame number
		@param position:	3ple<float>, position
		@param rotation:	3ple<float>, rotation
		"""
		self.frame = frame
		self.position = position
		self.rotation = rotation


class DrivingDemoLogParserBase:
	"""
	Parses the log generated from the demo files, see ACarlaSpectatorController::SaveCapturedAgentLocations()
	for the generation of these logs.

	@note: the rotator is a (pitch, roll, yaw) and not a view vector and is in degrees
	"""

	def __init__(self, fileName, nTRs = -1, integratedEyetracking = True):
		"""
		Constructor
		@param fileName:				str, name of file to parse
		@param nTRs:					int, number of TRs in this file
		@param integratedEyetracking:	bool, does this run have an integrated eyetracking calibration at the start?
		"""

		self.fileName = fileName
		self.nFrames = -1					# int, number of frames
		self.TRs = []						# list<int>, frames at which TRs begin
		self.elapsedTTLs = None				# 1d numpy array, number of elapsed TTLs at each frame
		self.TTLDown = None					# 1d numpy array, framewise indicators for when the TTL was pressed
		self.staticEntities = {}			# map<int, FramePosition>, ID-position record of static objects
		self.playerID = -1					# int, player ID
		self.playerPosition = None			# 2d array [frame, 3] of position vectors
		self.playerRotation = None			# 2d array [frame, 3] of view vectors
		self.vehiclePosition = {}			# map<int, 2d array> of all other vehicles' positions
		self.vehicleRotation = {}			# map<int, 2d array> of all other vehicles' view vectors
		self.pedestrianPosition = {}		# map<int, 2d array> of pedestrians' positions
		self.pedestrianRotation = {}		# map<int, 2d array> of pedestrians' view vectors
		self.FPS = 0						# int, fps of the log
		self.firstTRFrame = -1				# int, frame of the first TR
		self.playerHasControl = []			# list<bool> does player have control at each frame
		self.isAutoSteerOn = []				# list<bool> is car being autosteered at each frame
		self.throttle = []					# list<float> actual throttle value
		self.desiredThrottle = []			# list<float> desired throttle value
		self.steering = []					# list<float> steering wheel angle
		self.brake = []						# list<float> brake value
		self.gear = []						# list<int> gear
		self.handbrake = []					# list<bool> handbrake
		self.speed = []						# list<float> player speed
		self.displayedPrompt: List[DisplayedPromptType] = []
		self._nTRs = nTRs
		self.integratedEyetracking = integratedEyetracking

		self.synchronization = []			# synchronization signal on/off - for electrophysiology


	def Parse(self, fileName = None):
		"""
		Parses the log file, wrapper for deciding which parsing scheme to use
		@param fileName: 			str?, file to parse, defaults to value given in constructor
		@return:
		"""

		if (fileName is None):
			fileName = self.fileName

		if fileName[:3] == 's3:':
			path = fileName[5:]
			bucket = path.split('/')[0]
			import cottoncandy
			cloud = cottoncandy.get_interface(bucket)
			filePath = path[(len(bucket) + 1):]
			data = etree.parse(cloud.download_object(filePath))
		else:
			data = etree.parse(fileName)

		data = data.getroot()

		self.ParseRawLog(data)
		del data


	def ParseFrame(self, frame: Element, number: int) -> None:
		"""
		Grabs info out of a single frame
		@param frame:	a single frame of the data
		@param number:	expected number of this frame
		@return:
		"""
		if (number != int(frame.attrib['Number'])):
			raise IndexError('Sorted frame number does not match with indices')

		if (frame.attrib['TTL'] in ['true', '1']):  # get TTL info
			self.TTLDown[number] = 1

		self.elapsedTTLs[number] = int(frame.attrib['TotalTTL'])

		player = frame.find('Player')
		self.speed.append(float(player.attrib['Speed']))
		self.throttle.append(float(player.attrib['Throttle']))
		self.desiredThrottle.append(float(player.attrib['DesiredThrottle']))
		self.steering.append(float(player.attrib['Steering']))
		self.brake.append(float(player.attrib['Brake']))
		self.gear.append(int(player.attrib['Gear']))
		self.handbrake.append(player.attrib['Handbrake'] == '1')
		self.isAutoSteerOn.append(player.attrib['AutoSteer'] == '1')
		self.playerHasControl.append(player.attrib['PlayerControl'] == '1')

		try:
			self.displayedPrompt.append(DisplayedPromptType.FromString(player.attrib['Prompt']))
		except:	# log files recorded before March 2022 do not include the displayed prompt
			self.displayedPrompt.append(DisplayedPromptType.NoData)

		for entity in frame.findall('Entity'):  # get position/rotations of all entities
			ID = int(entity.attrib['ID'])
			position = [float(token) for token in entity.find('Position').text.split(',')]
			rotation = [float(token) for token in entity.find('Rotation').text.split(',')]

			if (ID == self.playerID):
				self.playerPosition[number, :] = position
				self.playerRotation[number, :] = rotation
			else:
				if (entity.attrib['Type'] == 'Pedestrian'):
					if (ID not in self.pedestrianPosition.keys()):
						# nan because AI entities do not exist for the entire recording
						self.pedestrianPosition[ID] = numpy.zeros([self.nFrames, 3]) * numpy.nan
						self.pedestrianRotation[ID] = numpy.zeros([self.nFrames, 3]) * numpy.nan
					self.pedestrianPosition[ID][number, :] = position
					self.pedestrianRotation[ID][number, :] = rotation
				else:  # entity.type == Vehicle
					if (ID not in self.vehiclePosition.keys()):
						self.vehiclePosition[ID] = numpy.zeros([self.nFrames, 3]) * numpy.nan
						self.vehicleRotation[ID] = numpy.zeros([self.nFrames, 3]) * numpy.nan
					self.vehiclePosition[ID][number, :] = position
					self.vehicleRotation[ID][number, :] = rotation

		sync = False
		if ('Beep' in frame.attrib):
			sync = int(frame.attrib['Beep']) > 0
		self.synchronization.append(sync)


	def ParseRawLog(self, data):
		"""
		Parses the logfile
		@param data:				lxml Element, root of the element tree
		@return:
		"""

		self.playerID = int(data.find('Player-ID').text)

		self.FPS = int(data.find('Capture-FPS').text)

		# parse static entities
		staticEntities = data.find('Static-Entities').findall('Entity')
		for staticEntity in staticEntities:
			self.staticEntities[int(staticEntity.attrib['ID'])] = FramePosition(-1, [float(token) for token in staticEntity.find('Position').text.split(',')], [float(token) for token in staticEntity.find('Rotation').text.split(',')])

		# parse frames
		frames = data.findall('Frame')
		frames.sort(key = lambda frame: int(frame.attrib['Number']))
		self.nFrames = len(frames)
		self.TTLDown = numpy.zeros(self.nFrames, dtype = numpy.int32)
		self.elapsedTTLs = numpy.zeros(self.nFrames, dtype = numpy.int32)

		self.playerPosition = numpy.zeros([self.nFrames, 3])
		self.playerRotation = numpy.zeros([self.nFrames, 3])

		# parse individual frames
		for frameNumber in range(self.nFrames):
			self.ParseFrame(frames[frameNumber], frameNumber)

		# because TTLs are unreliable, the log records the time of the first TTL in the player state,
		# which determines the first frame in the data
		secondsToFirstFrame = float(data.find('Seconds-To-Run-Start').text)
		self.firstTRFrame = int(self.FPS * secondsToFirstFrame) - 1	# because 0 indexing vs the nth frame, and this is an index
		if (self.firstTRFrame == -1):	# case when the run is auto triggered, the first TR frame is the first frame
			self.firstTRFrame = 0
		self._nTRs = self.elapsedTTLs[-1]

		# add in missing TTL start frames
		nMissing = 0
		for frameNumber in range(1, self.nFrames):
			if (self.TTLDown[frameNumber] == 0):
				if (self.elapsedTTLs[frameNumber] > self.elapsedTTLs[frameNumber - 1]):
					self.TTLDown[frameNumber] = 1
					nMissing += 1

		# get TTL starts
		keyChanges = numpy.diff(self.TTLDown)
		self.TRs = numpy.where(keyChanges == 1)[0] + 1

	@property
	def nTRs(self):
		"""
		Number of TRs; estimated from the TTL record when the log does not have a TTL count
		@return:	int, estimated number of TRs
		"""

		if self._nTRs > 0:
			return self._nTRs
		print('Warning: estimating from raw log that is most likely missing TTLs')
		return int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))


	def GetPlayerPositions(self, nTRs = None):
		"""
		Gets the player average position during each TR. It is highly recommended that nTRs be supplied for the correct number of TRs
		to be used. Assumes 2/2.0045 second TR
		@param nTRs:	int?, number of TRs, defaults to running to the last one available in the record
		@return:		2d array [time, dimension]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		averagePositions = numpy.zeros([nTRs, 3])
		for i in range(nTRs):
			start = int(self.firstTRFrame + i * self.FPS * 2.0045)
			end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
			averagePositions[i, :] = numpy.mean(self.playerPosition[start:end, :], 0)

		return averagePositions


	def RawPlayerPositions(self, nTRs = None):
		"""
		Gets the raw player positions at each frame during the run.
		It is highly recommended that nTRs be supplied for the correct number of TRs
		@param nTRs: 	int?, number of TRs, default to running to the last one available in the record
		@return:		2d array [time, dimension]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		nFrames = int(nTRs * self.FPS * 2.0045)

		return self.playerPosition[self.firstTRFrame:(self.firstTRFrame + nFrames), :]


	def GetPlayerRotations(self, nTRs = None):
		"""
		Like GetPlayerPositions, but for the rotation transformation
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		[n, (pitch, roll, yaw)]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		averageRotations = numpy.zeros([nTRs, 3])
		for i in range(nTRs):
			start = int(self.firstTRFrame + i * self.FPS * 2.0045)
			end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
			averageRotations[i, :] = numpy.mean(self.playerRotation[start:end, :], 0)

		return averageRotations


	def RawPlayerRotations(self, nTRs = None):
		"""
		Gets the rotation transformation at each frame during the run
		@param nTRs: 	int?, number of TRs, default to running to the last one available in the record
		@return:		2d array [time, (pitch, roll, yaw)]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		nFrames = int(nTRs * self.FPS * 2.0045)

		return self.playerRotation[self.firstTRFrame:(self.firstTRFrame + nFrames), :]


	def GetPlayerViewVectors(self, nTRs = None):
		"""
		Gets the view vector at each TR
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		2d array [time, view vector]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		rotations = self.GetPlayerRotations(nTRs)
		for i in range(nTRs):
			rotations[i, :] = Geometry.RotatorToVector(rotations[i, 0], rotations[i, 2])
		return rotations


	def RawViewVectors(self, nTRs = None):
		"""
		Gets the player view vector at each frame during the run
		@param nTRs: 	int?, number of TRs, default to running to the last one available in the record
		@return:		2d array [time, (pitch, roll, yaw)]
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		nFrames = int(nTRs * self.FPS * 2.0045)

		return Geometry.RotatorsToVectors(self.playerRotation[self.firstTRFrame:(self.firstTRFrame + nFrames), :])


	def GetVehiclePositions(self, nTRs = None):
		"""
		Gets positions of vehicles
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:	map<int, numpy.ndarray> key is unique vehicle ID, and value is position over time
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		out = {}
		for vehicle in self.vehiclePosition.keys():
			averagePositions = numpy.zeros([nTRs, 3])
			for i in range(nTRs):
				start = int(self.firstTRFrame + i * self.FPS * 2.0045)
				end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
				averagePositions[i, :] = numpy.mean(self.vehiclePosition[vehicle][start:end, :], 0)
			out[vehicle] = averagePositions

		return out


	def GetVehicleRotations(self, nTRs = None):
		"""
		Gets rotations of vehicles
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		out = {}
		for vehicle in self.vehiclePosition.keys():
			averagePositions = numpy.zeros([nTRs, 3])
			for i in range(nTRs):
				start = int(self.firstTRFrame + i * self.FPS * 2.0045)
				end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
				averagePositions[i, :] = numpy.mean(self.vehicleRotation[vehicle][start:end, :], 0)
			out[vehicle] = averagePositions

		return out


	def GetPedestrianPositions(self, nTRs = None):
		"""
		Gets positions of pedestrians
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:	map<int, numpy.ndarray> key is unique pedestrian ID, and value is position over time
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		out = {}
		for pedestrian in self.pedestrianPosition.keys():
			averagePositions = numpy.zeros([nTRs, 3])
			for i in range(nTRs):
				start = int(self.firstTRFrame + i * self.FPS * 2.0045)
				end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
				averagePositions[i, :] = numpy.mean(self.pedestrianPosition[pedestrian][start:end, :], 0)
			out[pedestrian] = averagePositions

		return out


	def GetPedestrianRotations(self, nTRs = None):
		"""
		Gets rotations of pedestrians
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:
		"""

		if (nTRs is None):
			nTRs = self.nTRs

		out = {}
		for pedestrian in self.pedestrianRotation.keys():
			averagePositions = numpy.zeros([nTRs, 3])
			for i in range(nTRs):
				start = int(self.firstTRFrame + i * self.FPS * 2.0045)
				end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
				averagePositions[i, :] = numpy.mean(self.pedestrianRotation[pedestrian][start:end, :], 0)
			out[pedestrian] = averagePositions

		return out


	def GetSpeed(self, nTRs = None):
		"""
		Gets average speed in each TR
		@param nTRs: 	int?, number of TRs supposed to be in this run
		@return: 1D array
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		out = numpy.zeros([nTRs])

		for TR in range(nTRs):
			start = int(self.firstTRFrame + TR * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			out[TR] = numpy.mean(self.speed[start:end])

		return out


	def GetRawSpeed(self, nTRs = None):
		"""
		Gets speed at each frame
		@param nTRs: 	int?, number of TRs supposed to be in this run
		@return: 1D array
		"""
		if (nTRs is None):
			nTRs = self.nTRs

		return numpy.array(self.speed[self.firstTRFrame:int(self.firstTRFrame + nTRs * self.FPS * 2.0045)])


	def GetVehicleRepresentations(self, minDistance = 500, maxDistance = 20000, distanceBins = 10, angleBins = 16, nTRs = None, binary = True,
								  names = False):
		"""
		Gets the representation of other vehicles in egocentric log-polar space. This pulls ground truth
		and will include vehicles that the subject may not be aware of (e.g. in a side street behind them).
		@param minDistance: 	float, min edge for distance bins in cm
		@param maxDistance: 	float, max edge for distance bins in cm
		@param distanceBins: 	int, number of distance bins
		@param angleBins: 		int, number of angle bins
		@param nTRs:			int?, number of TRs to calculate for
		@param binary:			bool, use binary features? else number of entities in bins
		@param names:			return list of names for the features instead of the features themselves?
		@return: [nTR x (distanceBins x angleBins)] feature timecourses, angles are contiguous
		"""
		if names:
			binNames = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins, names = True)
			return ['Vehicles {}'.format(point) for point in binNames]

		playerPositions = self.GetPlayerPositions(nTRs)
		playerViews = self.GetPlayerViewVectors(nTRs)

		vehiclePositions = self.GetVehiclePositions(nTRs)

		return DrivingDemoLogParserBase.GetEntityRepresentations(playerPositions, playerViews, vehiclePositions, minDistance,
																 maxDistance, distanceBins, angleBins, binary)


	def GetPedestrianRepresentations(self, minDistance = 500, maxDistance = 20000, distanceBins = 10, angleBins = 16, nTRs = None, binary = True,
									 names = False):
		"""
		Gets the representation of pedestrians in egocentric log-polar space. This pulls ground truth
		and will include pedestrians that the subject may not be aware of (e.g. in a side street behind them).
		@param minDistance: 	float, min edge for distance bins in cm
		@param maxDistance: 	float, max edge for distance bins in cm
		@param distanceBins: 	int, number of distance bins
		@param angleBins: 		int, number of angle bins
		@param nTRs:			int?, number of TRs to calculate for
		@param binary:			bool, use binary features? else number of entities in bins
		@param names:			return list of names for the features instead of the features themselves?
		@return: [nTR x (distanceBins x angleBins)] feature timecourses, angles are contiguous
		"""
		if names:
			binNames = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins, names = True)
			return ['Pedestrians {}'.format(point) for point in binNames]

		playerPositions = self.GetPlayerPositions(nTRs)
		playerViews = self.GetPlayerViewVectors(nTRs)

		pedestrianPositions = self.GetPedestrianPositions(nTRs)

		return DrivingDemoLogParserBase.GetEntityRepresentations(playerPositions, playerViews, pedestrianPositions, minDistance,
																 maxDistance, distanceBins, angleBins, binary)


	def GetDesiredThrottle(self):
		"""
		Gets throttle inputs integrated during each TR
		@return: 1d array<float> integrated throttle values
		"""
		out = numpy.zeros(self.nTRs)
		for TR in range(self.nTRs):
			start = int(self.firstTRFrame + TR * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			out[TR] = numpy.sum(self.desiredThrottle[start:end])
		return out


	def GetSteering(self):
		"""
		Gets rectified sum steering values in each TR
		@return: 2d array<float> of steering values [time, (left, right)]
		"""
		out = numpy.zeros([self.nTRs, 2])
		for TR in range(self.nTRs):
			start = int(self.firstTRFrame + TR * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			steering = numpy.array(self.steering[start:end])
			out[TR, 0] = numpy.sum(-1 * steering[steering < 0])
			out[TR, 1] = numpy.sum(steering[steering >= 0])
		return out


	def GetBrake(self):
		"""
		Gets brake inputs integrated during each TR
		@return: 1d array<float> integrated brake values
		"""
		out = numpy.zeros(self.nTRs)
		for TR in range(self.nTRs):
			start = int(self.firstTRFrame + TR * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			out[TR] = numpy.sum(self.brake[start:end])
		return out


	def GetThrottleAndBrake(self):
		"""
		Gets both desired throttle and brake by TR
		@return: 2d array [time, (throttle, brake)]
		"""
		out = numpy.zeros([self.nTRs, 2])
		out[:, 0] = self.GetDesiredThrottle()
		out[:, 1] = self.GetBrake()
		return out


	def GetControls(self, names = False):
		"""
		Gets both the throttle/brake and steering
		@param names:	return list of names for each feature instead of the feature values?
		@return:  2d array [time, (throttle, brake, left, right)]
		"""
		if names:
			return ['Throttle', 'Brake', 'Steer Left', 'Steer Right']

		out = numpy.zeros([self.nTRs, 4])
		out[:, :2] = self.GetThrottleAndBrake()
		out[:, 2:] = self.GetSteering()
		return out


	@staticmethod
	def GetEntityRepresentations(playerPositions, playerViews, entityPositions, minDistance, maxDistance, distanceBins, angleBins, binary):
		"""
		Gets representations of where other entities are in log-polar bins. This pulls ground truth and
		will include entities that the subject may not be aware of, e.g. in a side street behind them
		@param playerPositions:		[nTR x 2] array, player positions in xy plane
		@param playerViews:			[nTR x 2] array, player (unit) view vectors in xy plane
		@param entityPositions:		map<id, [nTR x 2] array>, entity positions at each TR
		@param minDistance:			float, min distance bin
		@param maxDistance:			float, max distance bin
		@param distanceBins:		int, number of distance bins
		@param angleBins:			int, number of angle bins
		@param binary:				bool, use binary features instead of number of entity in bin counts?
		@return:	[nTR x (distanceBins x angleBins)] feature timecourses, angles are contiguous
		"""

		# generate _generic_ log polar bins in egocentric space
		egocentricPoints = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins)

		representations = []
		for i in range(playerPositions.shape[0]):
			# avg view and position at this TR
			view = Geometry.cart2polar(playerViews[i, :2])
			position = playerPositions[i, :2]

			# rotate bin angles to align with this view vector being [0, 1]
			rotation = numpy.pi / 2
			rotation += view[0] - numpy.pi / 2
			thesePoints = egocentricPoints.copy()
			thesePoints[:, 0] += rotation

			# make points in world space
			points = Geometry.polar2cart(thesePoints)	# convert to cartesian points
			points[:, 0] += position[0]					# move to viewer position
			points[:, 1] += position[1]

			hasEntity = numpy.zeros([distanceBins * angleBins])  # 0 is contains nothing, 1+ is contains 1+ entities, bin values on this TR

			entityCurrentPositions = []
			for entity in entityPositions.keys():
				entityCurrentPositions.append(Point(entityPositions[entity][100, :2]))

			# iterate through each bin and see if it contains things
			for d in range(distanceBins):
				for a in range(angleBins):
					binVertices = []
					if (d == 0):
						binVertices.append(position)
						binVertices.append(points[a * distanceBins, :])
						binVertices.append(points[(a - 1) * distanceBins, :])
					else:
						binVertices.append(points[a * distanceBins + d - 1, :])
						binVertices.append(points[a * distanceBins + d, :])
						binVertices.append(points[(a - 1) * distanceBins + d, :])
						binVertices.append(points[(a - 1) * distanceBins + d - 1, :])

					aRot = a + 0
					if aRot >= angleBins:
						aRot -= angleBins
					bin = Polygon(binVertices)

					for locationPoint in entityCurrentPositions:
						if (bin.contains(locationPoint)):
							if binary:
								hasEntity[d * angleBins + aRot] = 1
							else:
								hasEntity[d * angleBins + aRot] += 1

			representations.append(hasEntity)
		return numpy.array(representations)
