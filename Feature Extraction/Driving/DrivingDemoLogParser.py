from __future__ import print_function
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from lxml import etree
import numpy
from shapely.geometry import Point, Polygon
from . import Geometry
from Driving.Geometry import GeneratePolarBinPoints
from scipy.ndimage import gaussian_filter1d

print("This is a legacy parser for demo files recorded before January 2020")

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


class DrivingDemoLogParser:
	"""
	Deprecated parser for demo logs recorded before January 2020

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
		self.staticEntities = {}			# map<int, FramePosition>, ID-position record of static objects
		self.playerID = -1					# int, player ID
		self.destinationLocations = []		# list<tuple<float, float>>, destination locations, indexed by their ID
		self.destinations = []				# list<int?>, current destination at each tick
		self.destinationNames = []			# list<str>, names of each destination
		self.playerPosition = None			# 2d array [frame, 3] of position vectors
		self.playerRotation = None			# 2d array [frame, 3] of view vectors
		self.vehiclePosition = {}			# map<int, 2d array> of all other vehicles' positions
		self.vehicleRotation = {}			# map<int, 2d array> of all other vehicles' view vectors
		self.pedestrianPosition = {}		# map<int, 2d array> of pedestrians' positions
		self.pedestrianRotation = {}		# map<int, 2d array> of pedestrians' view vectors
		self.FPS = 0						# int, fps of the log
		self.firstTRFrame = -1				# int, frame of the first TR
		self.throttle = []					# list<float>, throttle values
		self.brake = []						# list<float>, brake values
		self.steering = []					# list<float>, steering angles
		self._nTRs = nTRs
		self.integratedEyetracking = integratedEyetracking
		self.derivativeFilterSigma = 2.5	# gaussian filter sigma for computing derivatives

		self.isCondensedLog = False;

		self.Parse()


	def Parse(self, fileName = None, secondsToFirstFrame = None):
		"""
		Parses the log file, wrapper for deciding which parsing scheme to use
		@param fileName: 			str?, file to parse, defaults to value given in constructor
		@param secondsToFirstFrame:	float?, seconds in the demo into which the run starts, only useful for raw logs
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

		if data.tag == 'Driving-Experiment':
			self.ParseRawLog(data, secondsToFirstFrame)
		else:
			self.ParseCondensedLog(data)
			self.isCondensedLog = True


	def ParseRawLog(self, data, secondsToFirstFrame = None):
		"""
		Parses the logfile
		@param data:				lxml Element, root of the element tree
		@param secondsToFirstFrame:	float?, seconds in the demo into which the run starts. will override what's in the log
		@return:
		"""

		self.playerID = int(data.find('Player-ID').text)

		self.FPS = int(data.find('Capture-FPS').text)

		# parse destinations
		destinationElements = data.find('Destinations').findall('Destination')
		destinations = []
		for destinationElement in destinationElements:
			tokens = destinationElement.text.split(',')
			destinations.append((int(destinationElement.attrib['ID']), [float(tokens[0]), float(tokens[1])], destinationElement.attrib['Name']))
		destinations.sort(key = lambda element: element[0])
		for i in range(len(destinations)):
			self.destinationLocations.append(destinations[i][1])
			self.destinationNames.append(destinations[i][2])

		# parse static entities
		staticEntities = data.find('Static-Entities').findall('Entity')
		for staticEntity in staticEntities:
			self.staticEntities[int(staticEntity.attrib['ID'])] = FramePosition(-1, [float(token) for token in staticEntity.find('Position').text.split(',')], [float(token) for token in staticEntity.find('Rotation').text.split(',')])

		# parse frames
		frames = data.findall('Frame')
		frames.sort(key = lambda frame: int(frame.attrib['Number']))
		self.nFrames = len(frames)
		TTLdown = numpy.zeros(self.nFrames)

		self.playerPosition = numpy.zeros([self.nFrames, 3])
		self.playerRotation = numpy.zeros([self.nFrames, 3])

		for frameNumber in range(self.nFrames):
			frame = frames[frameNumber]
			if (frameNumber != int(frame.attrib['Number'])):
				raise IndexError('Sorted frame number does not match with indices')

			if (frame.attrib['TTL'] in ['true', '1']):						# get TTL info
				TTLdown[frameNumber] = 1

			self.destinations.append(int(frame.attrib['Destination']))		# get destination info

			# get control info
			try:
				self.brake.append(float(frame.attrib['Brake']))
				self.steering.append(float(frame.attrib['SteeringAngle']))
				self.throttle.append(float(frame.attrib['Throttle']))
			except:	# log files that do not record control values
				pass

			for entity in frame.findall('Entity'):							# get position/rotations of all entities
				ID = int(entity.attrib['ID'])
				position = [float(token) for token in entity.find('Position').text.split(',')]
				rotation = [float(token) for token in entity.find('Rotation').text.split(',')]

				if (ID == self.playerID):
					self.playerPosition[frameNumber, :] = position
					self.playerRotation[frameNumber, :] = rotation
				else:
					if (entity.attrib['Type'] == 'Pedestrian'):
						if (ID not in self.pedestrianPosition.keys()):
							self.pedestrianPosition[ID] = numpy.zeros([self.nFrames, 3])
							self.pedestrianRotation[ID] = numpy.zeros([self.nFrames, 3])
						self.pedestrianPosition[ID][frameNumber, :] = position
						self.pedestrianRotation[ID][frameNumber, :] = rotation
					else:	# entity.type == Vehicle
						if (ID not in self.vehiclePosition.keys()):
							self.vehiclePosition[ID] = numpy.zeros([self.nFrames, 3])
							self.vehicleRotation[ID] = numpy.zeros([self.nFrames, 3])
						self.vehiclePosition[ID][frameNumber, :] = position
						self.vehicleRotation[ID][frameNumber, :] = rotation

		# get TTL starts
		keyChanges = numpy.diff(TTLdown)
		self.TRs = numpy.where(keyChanges == 1)[0] + 1

		# because TTLs are unreliable, the log records either the time of the first TTL or the time of the first destination frame,
		# which determines the first frame in the data
		if secondsToFirstFrame is None:
			if data.find('Seconds-To-Run-Start') is not None:	# log files include this
				secondsToFirstFrame = float(data.find('Seconds-To-Run-Start').text)
			else:										# log files without this value use the first destination frame instead
				for i in range(self.nFrames):
					if (self.destinations[i] > -1):
						# Seconds-To-Destination is measured from the demo start rather than the run start, so it is only
						# correct for logs in which the value was entered by hand relative to run start
						if data.find('Seconds-To-Destination') is not None:  # log files include this
							secondsToFirstDestination = float(data.find('Seconds-To-Destination').text)
						else:
							secondsToFirstDestination = 86 if self.integratedEyetracking else 8  # the first destination is 86 seconds into the scan with eyetracking, or 8 seconds (5 TRs) without eyetracking
						secondsToFirstFrame = float(i) / self.FPS - secondsToFirstDestination
						break
		self.firstTRFrame = int(self.FPS * secondsToFirstFrame)

		del data

	def ParseCondensedLog(self, data):
		"""
		Parses the condensed log
		@param data:	lxml element tree of the root
		@return:
		"""
		self.playerID = int(data.find('Player-ID').text)
		self.FPS = int(data.find('Capture-FPS').text)
		self.firstTRFrame = int(data.find('First-Frame').text)


		# parse destinations
		destinationElements = data.find('Destinations').findall('Destination')
		destinations = []
		for destinationElement in destinationElements:
			tokens = destinationElement.text.split(',')
			destinations.append((int(destinationElement.attrib['ID']), [float(tokens[0]), float(tokens[1])], destinationElement.attrib['Name']))
		destinations.sort(key = lambda element: element[0])
		for i in range(len(destinations)):
			self.destinationLocations.append(destinations[i][1])
			self.destinationNames.append(destinations[i][2])

		# parse static entities
		staticEntities = data.find('Static-Entities').findall('Entity')
		for staticEntity in staticEntities:
			self.staticEntities[int(staticEntity.attrib['ID'])] = FramePosition(-1, [float(token) for token in staticEntity.find('Position').text.split(',')], [float(token) for token in staticEntity.find('Rotation').text.split(',')])

		# parse destination sequence
		destination = []
		for element in data.find('Destination-Sequence').findall('TR'):
			destination.append((int(element.attrib['Index']), int(float(element.text))))
		destination.sort(key = lambda e: e[0])
		for i in range(len(destination)):
			self.destinations.append(destination[i][1])

		# parse player positions
		playerPositions = []
		playerRotations = []
		for frame in data.find('Player').findall('TR'):
			position = frame.find('Position').text.split(',')
			rotation = frame.find('Rotation').text.split(',')
			index = int(frame.attrib['Index'])
			playerPositions.append((index, [float(token) for token in position]))
			playerRotations.append((index, [float(token) for token in rotation]))
		playerPositions.sort(key = lambda e: e[0])
		playerRotations.sort(key = lambda e: e[0])

		self.playerPosition = numpy.array([element[1] for element in playerPositions])
		self.playerRotation = numpy.array([element[1] for element in playerRotations])

		self._nTRs = self.playerRotation.shape[0]

		# parse vehicle positions
		vehicles = data.find('Vehicles').findall('Vehicle')
		for vehicle in vehicles:
			ID = int(vehicle.attrib['ID'])
			vehiclePosition = []
			vehicleRotation = []
			for frame in vehicle.findall('TR'):
				position = frame.find('Position').text.split(',')
				rotation = frame.find('Rotation').text.split(',')
				index = int(frame.attrib['Index'])
				vehiclePosition.append((index, [float(token) for token in position]))
				vehicleRotation.append((index, [float(token) for token in rotation]))
			vehiclePosition.sort(key = lambda element: element[0])
			vehicleRotation.sort(key = lambda element: element[0])
			self.vehiclePosition[ID] = numpy.array([element[1] for element in vehiclePosition])
			self.vehicleRotation[ID] = numpy.array([element[1] for element in vehicleRotation])

		# parse pedestrian positions
		pedestrians = data.find('Pedestrians').findall('Pedestrian')
		for pedestrian in pedestrians:
			ID = int(pedestrian.attrib['ID'])
			pedestrianPosition = []
			pedestrianRotation = []
			for frame in pedestrian.findall('TR'):
				position = frame.find('Position').text.split(',')
				rotation = frame.find('Rotation').text.split(',')
				index = int(frame.attrib['Index'])
				pedestrianPosition.append((index, [float(token) for token in position]))
				pedestrianRotation.append((index, [float(token) for token in rotation]))
			pedestrianPosition.sort(key = lambda element: element[0])
			pedestrianRotation.sort(key = lambda element: element[0])
			self.pedestrianPosition[ID] = numpy.array([element[1] for element in pedestrianPosition])
			self.pedestrianRotation[ID] = numpy.array([element[1] for element in pedestrianRotation])

		del data


	@property
	def nTRs(self):
		"""
		Number of TRs; not accurate if not a condensed log
		@return:
		"""
		if self.isCondensedLog:
			return self.playerPosition.shape[0]
		else:
			if self._nTRs > 0:
				return int(self._nTRs)
			print('Warning: estimating from raw log that is most likely missing TTLs')
			return int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))


	def GetPlayerPositions(self, nTRs = None):
		"""
		Gets the player average position during each TR. It is highly recommended that nTRs be supplied for the correct number of TRs
		to be used. Assumes 2/2.0045 second TR
		@param nTRs:	int?, number of TRs, defaults to running to the last one available in the record
		@return:		2d array [time, dimension]
		"""

		if (self.isCondensedLog):
			return self.playerPosition

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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
		if (self.isCondensedLog):
			raise AttributeError('Not a raw log')

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		nFrames = int(nTRs * self.FPS * 2.0045)

		return self.playerPosition[self.firstTRFrame:(self.firstTRFrame + nFrames), :]


	def GetPlayerRotations(self, nTRs = None):
		"""
		Like GetPlayerPositions, but for the rotation transformation
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		[n, (pitch, roll, yaw)]
		"""

		if (self.isCondensedLog):
			return self.playerRotation

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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
		if (self.isCondensedLog):
			raise AttributeError('Not a raw log')

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		nFrames = int(nTRs * self.FPS * 2.0045)

		return self.playerRotation[self.firstTRFrame:(self.firstTRFrame + nFrames), :]


	def GetPlayerViewVectors(self, nTRs = None):
		"""
		Gets the view vector at each TR
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		2d array [time, view vector]
		"""

		if (nTRs is None):
			if (self.isCondensedLog):
				nTRs = self.nTRs
			else:
				nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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
		if (self.isCondensedLog):
			raise AttributeError('Not a raw log')

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		nFrames = int(nTRs * self.FPS * 2.0045)

		return Geometry.RotatorsToVectors(self.playerRotation[self.firstTRFrame:(self.firstTRFrame + nFrames), :])
	
	
	def Derivatives(self, values):
		"""
		Computes frame-wise derivatives of the given values, and smooths the output with a gaussian filter
		Use the .derivativeFilterSigma property to set the width of the filter. Set that to 0
		to disable filtering
		@param values: 
		@return: 
		"""
		derivative = numpy.zeros_like(values)
		derivative[0, :] = (values[1, :] - values[0, :]) * self.FPS
		for i in range(1, derivative.shape[0] - 1):
			before = i - 1
			after = i + 1
			v = (values[i, :] - values[before, :]) + (values[after, :] - values[i, :])
			v /= 2
			derivative[i, :] = v * self.FPS
		derivative[-1, :] = (values[-1, :] - values[-2, :]) * self.FPS
		if self.derivativeFilterSigma > 0:
			for i in range(values.shape[1]):
				derivative[:, i] = gaussian_filter1d(derivative[:, i], self.derivativeFilterSigma)
		return derivative


	def RawVelocities(self, nTRs = None):
		"""
		Computes the frame-wise velocities as the average of the (t-1)-t and t-(t+1) velocities
		@param nTRs:	int?, number of TRs, default to running to the last one available in the record
		@return:	2d array [time, (x, y, z) velocities]
		"""
		location = self.RawPlayerPositions(nTRs)
		
		return self.Derivatives(location)


	def RawAccelerations(self, nTRs = None):
		"""
		Get acceleration in world coordinates
		@param nTRs:
		@return:	2d array [time, (x, y, z) accelerations]
		"""
		velocity = self.RawVelocities(nTRs)
		return self.Derivatives(velocity)
	
	
	def ProjectToEgoForward(self, values, nTRs):
		"""

		@param values:
		@param nTRs:
		@return:
		"""
		rotations = self.RawPlayerRotations(nTRs)
		forward = numpy.zeros([rotations.shape[0], 2])
		forward[:, 0] = numpy.cos(numpy.pi * rotations[:, 2] / 180)
		forward[:, 1] = numpy.sin(numpy.pi * rotations[:, 2] / 180)
		side = numpy.zeros([rotations.shape[0], 2])
		side[:, 0] = numpy.cos(numpy.pi * (rotations[:, 2] + 90) / 180)
		side[:, 1] = numpy.sin(numpy.pi * (rotations[:, 2] + 90) / 180)
	
		out = numpy.zeros_like(forward)
		for i in range(out.shape[0]):
			out[i, 0] = numpy.dot(values[i, :2], forward[i, :])
			out[i, 1] = numpy.dot(values[i, :2], side[i, :])
		return out


	def RawEgoAccelerations(self, nTRs = None):
		"""
		Get acceleration in the forward reference frame on the XY plane
		@param nTRs:
		@return:
		"""
		accelerations = self.RawAccelerations(nTRs)
		return self.ProjectToEgoForward(accelerations, nTRs)
		


	def RawSpeeds(self, nTRs = None):
		"""
		Computes the framewise speeds: difference from velocities in that these are not in world x,y,z but rather
		projected as a forward and sideways speeds based on the orientation of the car
		@param nTRs:	int?, number of TRs, default to running to the last one available in the record
		@return:	2d array [time, (forward speed, sideways speed)]
		"""
		velocities = self.RawVelocities(nTRs)
		return self.ProjectToEgoForward(velocities, nTRs)


	def GetPlayerSpeeds(self, nTRs = None):
		"""
		Gets the average speed at each TR
		@param nTRs:
		@return:
		"""
		rawSpeeds = self.RawSpeeds(nTRs)
		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		out = numpy.zeros([nTRs, 2])
		for i in range(nTRs):
			start = int(i * self.FPS * 2.0045)
			end = int((i + 1) * self.FPS * 2.0045)
			out[i, :] = numpy.mean(rawSpeeds[start:end], axis = 0)
		return out


	def GetDestinations(self, nTRs = None):
		"""
		Like GetPlayerPositions, but for the destination. If at least one frame in a TR has a destination, it will be set for the entire TR
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:		array<int>, id of destination at each TR
		"""

		if (self.isCondensedLog):
			return self.destinations

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		destinations = numpy.ones(int(nTRs)) * -1
		for i in range(nTRs):
			start = int(self.firstTRFrame + i * self.FPS * 2.0045)
			end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
			for frame in range(start, end):
				if (self.destinations[frame] > -1):
					destinations[i] = self.destinations[frame]	# a single TR can never have more than one destination
					break

		return destinations.astype(numpy.int32)


	def GetVehiclePositions(self, nTRs = None):
		"""
		Gets positions of vehicles
		@param nTRs:	int?, number of TRs supposed to be in this run
		@return:
		"""

		if (self.isCondensedLog):
			return self.vehiclePosition

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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

		if (self.isCondensedLog):
			return self.vehicleRotation

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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
		@return:
		"""

		if (self.isCondensedLog):
			return self.pedestrianPosition

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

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

		if (self.isCondensedLog):
			return self.pedestrianRotation

		if (nTRs is None):
			nTRs = int((self.TRs[-1] - self.firstTRFrame) / (self.FPS * 2.0045))

		out = {}
		for pedestrian in self.pedestrianRotation.keys():
			averagePositions = numpy.zeros([nTRs, 3])
			for i in range(nTRs):
				start = int(self.firstTRFrame + i * self.FPS * 2.0045)
				end = int(self.firstTRFrame + (i + 1) * self.FPS * 2.0045)
				averagePositions[i, :] = numpy.mean(self.pedestrianRotation[pedestrian][start:end, :], 0)
			out[pedestrian] = averagePositions

		return out


	def GetVectorToTarget(self, nTRs = None, allocentric = False):
		"""
		Gets the average egocentric vector to the destination at each TR
		@param nTRs:		int?, number of TRs supposed to be in this run
		@param allocentric:	bool, allocentric and not egocentric instead?
		@return:
		"""
		if ((nTRs is None) and self.isCondensedLog):
			nTRs = self.nTRs

		positions = self.GetPlayerPositions(nTRs)
		rotations = self.GetPlayerRotations(nTRs)
		destinations = self.GetDestinations(nTRs)					# these are the identities of the destinations

		targetVector = numpy.zeros([nTRs, 2])

		for i in range(nTRs):
			if (destinations[i] < 0):
				targetVector[i, :] = numpy.nan
				continue

			allocentricVector = self.destinationLocations[destinations[i]] - positions[i, :2]
			if allocentric:
				targetVector[i, :] = allocentricVector
			else:
				rotationMatrix = Geometry.rotationMatrix(Geometry.RotatorToVector(rotations[i, 0], rotations[i, 2])[:2], numpy.array([0, 1]))  # rotations indexed as pitch, roll, yaw
				egocentricVector = numpy.dot(rotationMatrix, allocentricVector)
				targetVector[i, :] = egocentricVector

		return targetVector


	def GetFractionBeelineDistanceRemainingAtEnd(self, nTRs = None):
		"""
		For correcting path-based features at the last TR. Uses the fraction of beeline
		distance remaining to estimate the fraction of path travelled, instead of
		treating the end of the run as arrival
		@param nTRs: 	number of TRs supposed to be in this run
		@return: [0-1] fraction of beeline distance remaining, -1 if not in a segment
		"""
		vectors = self.GetVectorToTarget(nTRs)
		if (numpy.isnan(vectors[-1, 0])):
			return -1

		lastStart = 0
		for i in range(vectors.shape[0] - 1, 1, -1):
			if numpy.isnan(vectors[i - 1, 0]):
				lastStart = i
				break

		return numpy.linalg.norm(vectors[-1, :]) / numpy.linalg.norm(vectors[lastStart, :])


	def GetVehicleRepresentations(self, minDistance = 500, maxDistance = 20000, distanceBins = 10, angleBins = 16, nTRs = None, binary = True):
		"""
		Gets the representation of other vehicles in egocentric log-polar space. This pulls ground truth
		and will include vehicles that the subject may not be aware of (e.g. in a side street behind them).
		@param minDistance: 	float, min edge for distance bins in cm
		@param maxDistance: 	float, max edge for distance bins in cm
		@param distanceBins: 	int, number of distance bins
		@param angleBins: 		int, number of angle bins
		@param nTRs:			int?, number of TRs to calculate for
		@param binary:			bool, use binary features? else number of entities in bins
		@return: [nTR x (distanceBins x angleBins)] feature timecourses, angles are contiguous
		"""

		playerPositions = self.GetPlayerPositions(nTRs)
		playerViews = self.GetPlayerViewVectors(nTRs)

		vehiclePositions = self.GetVehiclePositions(nTRs)

		return DrivingDemoLogParser.GetEntityRepresentations(playerPositions, playerViews, vehiclePositions, minDistance,
																 maxDistance, distanceBins, angleBins, binary)


	def GetPedestrianRepresentations(self, minDistance = 500, maxDistance = 20000, distanceBins = 10, angleBins = 16, nTRs = None, binary = True):
		"""
		Gets the representation of pedestrians in egocentric log-polar space. This pulls ground truth
		and will include pedestrians that the subject may not be aware of (e.g. in a side street behind them).
		@param minDistance: 	float, min edge for distance bins in cm
		@param maxDistance: 	float, max edge for distance bins in cm
		@param distanceBins: 	int, number of distance bins
		@param angleBins: 		int, number of angle bins
		@param nTRs:			int?, number of TRs to calculate for
		@param binary:			bool, use binary features? else number of entities in bins
		@return: [nTR x (distanceBins x angleBins)] feature timecourses, angles are contiguous
		"""

		playerPositions = self.GetPlayerPositions(nTRs)
		playerViews = self.GetPlayerViewVectors(nTRs)

		pedestrianPositions = self.GetPedestrianPositions(nTRs)

		return DrivingDemoLogParser.GetEntityRepresentations(playerPositions, playerViews, pedestrianPositions, minDistance,
																 maxDistance, distanceBins, angleBins, binary)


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
		egocentricPoints = GeneratePolarBinPoints(minDistance, maxDistance, distanceBins, angleBins) # polar points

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


	def SaveCondensedFile(self, fileName, nTRs):
		"""
		Saves out a file that only has TR information instead of frames because parsing full logs takes a long time
		@param fileName: 	str, name of file to write
		@param nTRs:		int? number of TRs
		@return:
		"""
		root = Element('Driving-Experiment-Condensed')
		element = SubElement(root, 'Player-ID')
		element.text = str(self.playerID)

		element = SubElement(root, 'Capture-FPS')
		element.text = '{:d}'.format(int(self.FPS))

		element = SubElement(root, 'First-Frame')
		element.text = '{:d}'.format(int(self.firstTRFrame))

		# destinations
		element = SubElement(root, 'Destinations')
		for i in range(len(self.destinationLocations)):
			item = SubElement(element, 'Destination', {'ID': str(i), 'Name': self.destinationNames[i]})
			item.text = '{},{}'.format(self.destinationLocations[i][0], self.destinationLocations[i][1])

		# static entities
		element = SubElement(root, 'Static-Entities')
		for id in self.staticEntities.keys():
			item = SubElement(element, 'Entity', {'ID': str(id), 'Type': 'Road Sign'})
			property = SubElement(item, 'Position')
			property.text = '{},{},{}'.format(self.staticEntities[id].position[0], self.staticEntities[id].position[1], self.staticEntities[id].position[2])
			property = SubElement(item, 'Rotation')
			property.text = '{},{},{}'.format(self.staticEntities[id].rotation[0], self.staticEntities[id].rotation[1], self.staticEntities[id].rotation[2])

		# destination sequence
		destinations = self.GetDestinations(nTRs)
		element = SubElement(root, 'Destination-Sequence')
		for i in range(nTRs):
			item = SubElement(element, 'TR', {'Index': str(i)})
			item.text = '{:d}'.format(int(destinations[i]))

		# player info
		playerPosition = self.GetPlayerPositions(nTRs)
		playerRotation = self.GetPlayerRotations(nTRs)
		element = SubElement(root, 'Player')
		for TR in range(playerPosition.shape[0]):
			item = SubElement(element, 'TR', {'Index': str(TR)})
			property = SubElement(item, 'Position')
			property.text = '{},{},{}'.format(playerPosition[TR, 0], playerPosition[TR, 1], playerPosition[TR, 2])
			property = SubElement(item, 'Rotation')
			property.text = '{},{},{}'.format(playerRotation[TR, 0], playerRotation[TR, 1], playerRotation[TR, 2])

		# vehicles info
		vehiclePositions = self.GetVehiclePositions(nTRs)
		vehicleRotations = self.GetVehicleRotations(nTRs)
		element = SubElement(root, 'Vehicles')
		for vehicle in vehiclePositions.keys():
			item = SubElement(element, 'Vehicle', {"ID": str(vehicle)})
			for TR in range(vehiclePositions[vehicle].shape[0]):
				entry = SubElement(item, 'TR', {'Index': str(TR)})
				property = SubElement(entry, 'Position')
				property.text = '{},{},{}'.format(vehiclePositions[vehicle][TR, 0], vehiclePositions[vehicle][TR, 1], vehiclePositions[vehicle][TR, 2])
				property = SubElement(entry, 'Rotation')
				property.text = '{},{},{}'.format(vehicleRotations[vehicle][TR, 0], vehicleRotations[vehicle][TR, 1], vehicleRotations[vehicle][TR, 2])

		# pedestrians info
		pedestrianPositions = self.GetPedestrianPositions(nTRs)
		pedestrianRotations = self.GetPedestrianRotations(nTRs)
		element = SubElement(root, 'Pedestrians')
		for pedestrian in pedestrianPositions.keys():
			item = SubElement(element, 'Pedestrian', {"ID": str(pedestrian)})
			for TR in range(pedestrianPositions[pedestrian].shape[0]):
				entry = SubElement(item, 'TR', {'Index': str(TR)})
				property = SubElement(entry, 'Position')
				property.text = '{},{},{}'.format(pedestrianPositions[pedestrian][TR, 0], pedestrianPositions[pedestrian][TR, 1], pedestrianPositions[pedestrian][TR, 2])
				property = SubElement(entry, 'Rotation')
				property.text = '{},{},{}'.format(pedestrianRotations[pedestrian][TR, 0], pedestrianRotations[pedestrian][TR, 1], pedestrianRotations[pedestrian][TR, 2])

		outFile = open(fileName, 'w')
		outFile.write(prettyXML(root))
		outFile.close()


	def RawDestinations(self, nTRs = None):
		"""
		Gets the destinations per tick
		@param nTRs: 	int?, number of TRs supposed to be in this run
		@return: 		array<int>, id of destination at each tick
		"""
		if (nTRs is None):
			nTRs = self.nTRs
		nFrames = int(nTRs * self.FPS * 2.0045)
		return self.destinations[self.firstTRFrame:(self.firstTRFrame + nFrames)]


	def GetRawIsSegment(self, nTRs = None):
		"""
		Destinations per tick
		@param nTRs:  number of TRs, if none will use the one stored in the parser
		@return:  array<0, 1> 0 if not a segment, 1 if yes
		"""
		destinations = self.RawDestinations(nTRs)
		isSegment = numpy.array(destinations) > -1
		return isSegment.astype(numpy.int32)


	def GetIsSegment(self, nTRs = None):
		"""
		Get whether is a navigation segment or not at each TR
		@param nTRs:  number of TRs, if none will use the one stored in the parser
		@return:  array<0, 1> 0 if not a segment, 1 if yes
		"""
		destinations = numpy.array(self.GetDestinations(nTRs))
		isSegment = destinations > -1
		return isSegment.astype(numpy.int32)


	def GetDesiredThrottle(self):
		"""
		Gets throttle inputs integrated during each TR
		@return: 1d array<float> integrated throttle values
		"""
		out = numpy.zeros(self.nTRs)
		for TR in range(self.nTRs):
			start = int(self.firstTRFrame + TR * self.FPS * 2.0045)
			end = int(start + self.FPS * 2.0045)
			out[TR] = numpy.sum(self.throttle[start:end])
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
			out[TR, 0] = numpy.mean(-1 * steering[steering < 0])
			out[TR, 1] = numpy.mean(steering[steering >= 0])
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
		try:
			out[:, :2] = self.GetThrottleAndBrake()
			out[:, 2:] = self.GetSteering()
		except:
			print('Controls not stored in this log; returning 0s')
		return out