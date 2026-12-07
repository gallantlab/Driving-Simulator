from enum import IntEnum

class SemanticCategories(IntEnum):
	"""
	Categories used in the semantic segmentation images
	"""
	Void = 0,
	Buildings = 1,
	Fences = 2,
	Other = 3,
	Pedestrians = 4,
	Poles = 5,
	Roadlines = 6,
	Roads = 7,
	Sidewalks = 8,
	Foliage = 9,
	Vehicles = 10,
	Walls = 11,
	TrafficSigns = 12,
	Fields = 13,
	Self = 14,
	Ground = 15,
	# stuff for learning
	Target = 16,
	DirectionArrow = 17,
	Minimap = 18,
	Prompt = 19,
	CompassAndStreetName = 20,
	Speedometer = 21,
	VisitedCounter = 22,
	GoToPrompt = 23,
	ArrivedPrompt = 24,
	LostPrompt = 25,
	QueryConfidencePrompt = 26,
	ConfidenceLow = 27,
	ConfidenceLowMed = 28,
	ConfidenceMed = 29,
	ConfidenceMedHigh = 30,
	ConfidenceHigh = 31,
	ConfidenceNoResponse = 32,
	MAX_WORLD_VALUE = 15,		# everything above this is HUD

def SemanticCategoryList():
	"""
	Gets a list of the category names
	@return:
	"""
	items = list(SemanticCategories.__members__.keys())[:-1]
	out = []
	for item in items:
		if ('_' in item):
			out.append(item.replace('_', ' '))
		else:
			sanitized = item[0]
			for i in range(1, len(item) - 1):
				if (item[i].isupper()):
					sanitized += ' '
				sanitized += item[i]
			sanitized += item[-1]
			out.append(sanitized)
	return out


class DisplayedPromptType(IntEnum):
	"""
	Prompt types, see EDisplayedPromptType in MRIPlayerState.h
	"""
	NONE = 0,
	GoTo = 1,
	Arrive = 2,
	Lost = 3,
	QueryConfidence = 4,
	ConfidenceLow = 5,
	ConfidenceLowMed = 6,
	ConfidenceMed = 7,
	ConfidenceMedHigh = 8,
	ConfidenceHigh = 9,
	ConfidenceNoResponse = 10,

	Unknown = 11,
	NoData = 12,

	@staticmethod
	def FromInt(value) -> 'DisplayedPromptType':
		"""
		Conversion from in
		@param value:
		@return:
		"""
		try:
			return DisplayedPromptType(value)
		except:
			return DisplayedPromptType.Unknown

	@staticmethod
	def FromString(string) -> 'DisplayedPromptType':
		"""
		For reading from a log file
		@param string:
		@return:
		"""
		value = int(string)
		return DisplayedPromptType.FromInt(value)


PROMPT_TYPE_TO_SEMSEG_CATEGORY = {
	DisplayedPromptType.NONE:					None,
	DisplayedPromptType.GoTo:					SemanticCategories.GoToPrompt,
	DisplayedPromptType.Arrive:					SemanticCategories.ArrivedPrompt,
	DisplayedPromptType.Lost:					SemanticCategories.LostPrompt,
	DisplayedPromptType.QueryConfidence:		SemanticCategories.QueryConfidencePrompt,
	DisplayedPromptType.ConfidenceLow:			SemanticCategories.ConfidenceLow,
	DisplayedPromptType.ConfidenceLowMed:		SemanticCategories.ConfidenceLowMed,
	DisplayedPromptType.ConfidenceMed:			SemanticCategories.ConfidenceMed,
	DisplayedPromptType.ConfidenceMedHigh:		SemanticCategories.ConfidenceMedHigh,
	DisplayedPromptType.ConfidenceHigh:			SemanticCategories.ConfidenceHigh,
	DisplayedPromptType.ConfidenceNoResponse:	SemanticCategories.ConfidenceNoResponse,
	DisplayedPromptType.Unknown:				SemanticCategories.Prompt
}